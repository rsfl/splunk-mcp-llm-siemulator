# custom_callbacks.py - LiteLLM -> Splunk HEC callback for TA-llmgateway
# Place in your LiteLLM working directory and reference in config.yaml:
#   litellm_settings:
#     callbacks: custom_callbacks.proxy_handler_instance
#
# Configure with environment variables:
#   SPLUNK_HEC_URL         https://<splunk-host>:8088/services/collector/event
#   SPLUNK_HEC_TOKEN       HEC token (required)
#   SPLUNK_HEC_INDEX       default: llmgateway
#   SPLUNK_HEC_CA_FILE     CA bundle for a private or self-signed Splunk certificate
#   SPLUNK_HEC_VERIFY_TLS  set to "false" only for a lab. Affects HEC calls only

import asyncio
import datetime
import json
import os
import ssl
import urllib.request

from litellm.integrations.custom_logger import CustomLogger

HEC_URL = os.environ.get("SPLUNK_HEC_URL", "https://localhost:8088/services/collector/event")
HEC_TOKEN = os.environ.get("SPLUNK_HEC_TOKEN", "")
HEC_INDEX = os.environ.get("SPLUNK_HEC_INDEX", "llmgateway")


def _tls_context():
    """TLS settings for the HEC connection only. LiteLLM's own connections are not touched."""
    context = ssl.create_default_context(cafile=os.environ.get("SPLUNK_HEC_CA_FILE"))
    if os.environ.get("SPLUNK_HEC_VERIFY_TLS", "true").lower() == "false":
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


TLS_CONTEXT = _tls_context()


def _safe(obj):
    try:
        json.dumps(obj)
        return obj
    except Exception:
        if isinstance(obj, dict):
            return {str(k): _safe(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [_safe(x) for x in obj]
        if hasattr(obj, "model_dump"):
            try:
                return _safe(obj.model_dump())
            except Exception:
                pass
        return str(obj)


def _text(content):
    """Text of a message content: a string, or a list of content blocks."""
    if isinstance(content, list):
        return " ".join(c["text"] for c in content if isinstance(c, dict) and c.get("text"))
    return str(content or "")


def _utc(moment):
    """LiteLLM passes naive local times. astimezone() reads them as local."""
    return moment.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class SplunkHECHandler(CustomLogger):
    def log_success_event(self, kwargs, response_obj, start_time, end_time):
        self._send(kwargs, response_obj, start_time, end_time, "success")

    def log_failure_event(self, kwargs, response_obj, start_time, end_time):
        self._send(kwargs, response_obj, start_time, end_time, "error")

    # In a thread, so a slow HEC endpoint does not stall the proxy's event loop
    async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
        await asyncio.to_thread(self._send, kwargs, response_obj, start_time, end_time, "success")

    async def async_log_failure_event(self, kwargs, response_obj, start_time, end_time):
        await asyncio.to_thread(self._send, kwargs, response_obj, start_time, end_time, "error")

    def _send(self, kwargs, response_obj, start_time, end_time, status):
        try:
            if not HEC_TOKEN:
                raise RuntimeError("SPLUNK_HEC_TOKEN is not set")
            event = self._event(kwargs, response_obj, start_time, end_time, status)
            payload = json.dumps({
                "time": round(start_time.timestamp(), 3),
                "event": event,
                "index": HEC_INDEX,
                "sourcetype": "llmgateway:litellm",
                "source": "litellm:proxy",
            }, ensure_ascii=False).encode("utf-8", "replace")
            request = urllib.request.Request(
                HEC_URL, data=payload,
                headers={"Authorization": "Splunk " + HEC_TOKEN, "Content-Type": "application/json"},
                method="POST")
            with urllib.request.urlopen(request, timeout=5, context=TLS_CONTEXT):  # raises on HTTP errors
                pass
            print("[SplunkHEC] OK model=%s tokens=%s" % (event.get("model"), event.get("total_tokens")))
        except Exception as e:
            print("[SplunkHEC] Error: " + str(e))

    @staticmethod
    def _event(kwargs, response_obj, start_time, end_time, status):
        slo = kwargs.get("standard_logging_object") or {}
        slo_metadata = slo.get("metadata") or {}
        litellm_params = kwargs.get("litellm_params") or {}
        metadata = litellm_params.get("metadata") or {}
        usage = getattr(response_obj, "usage", None)

        # "messages" can also be a plain string (text completion)
        messages = kwargs.get("messages") or kwargs.get("input") or []
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        messages = [m for m in messages if isinstance(m, dict)]
        systems = [_text(m.get("content")) for m in messages if m.get("role") in ("system", "developer")]
        users = [_text(m.get("content")) for m in messages if m.get("role") == "user"]

        output_text, finish_reason, tool_calls = "", None, None
        choices = getattr(response_obj, "choices", None)
        if choices:
            message = getattr(choices[0], "message", None)
            output_text = _text(getattr(message, "content", None))
            finish_reason = getattr(choices[0], "finish_reason", None)
            tool_calls = getattr(message, "tool_calls", None)

        event = {
            "timestamp": _utc(start_time),
            "gateway": "litellm",
            "status": status,
            "model": kwargs.get("model"),
            "model_group": metadata.get("model_group"),
            "deployment": metadata.get("deployment"),
            "custom_llm_provider": litellm_params.get("custom_llm_provider"),
            "api_base": kwargs.get("api_base") or litellm_params.get("api_base"),
            "call_type": kwargs.get("call_type"),
            "stream": bool(kwargs.get("stream")),
            "finish_reason": finish_reason,
            "num_messages": len(messages),
            "response_cost": kwargs.get("response_cost", slo.get("response_cost")) or 0,
            "cache_hit": bool(kwargs.get("cache_hit")),
            "request_id": slo.get("id"),
            "call_id": kwargs.get("litellm_call_id"),
            "trace_id": metadata.get("trace_id") or slo.get("trace_id"),
            "session_id": metadata.get("session_id") or slo.get("session_id"),
            "user": kwargs.get("user") or slo.get("end_user"),
            "api_key_alias": metadata.get("user_api_key_alias"),
            "team_alias": metadata.get("user_api_key_team_alias"),
            "requester_ip": slo_metadata.get("requester_ip_address") or slo.get("requester_ip_address"),
            "user_agent": slo_metadata.get("user_agent") or slo.get("user_agent"),
            "route": slo_metadata.get("user_api_key_request_route"),
            "latency_ms": int((end_time - start_time).total_seconds() * 1000),
            "start_time": _utc(start_time),
            "end_time": _utc(end_time),
            "exception": str(kwargs.get("exception") or "") if status == "error" else None,
        }
        for name in ("prompt_tokens", "completion_tokens", "total_tokens"):
            event[name] = getattr(usage, name, None) or slo.get(name) or 0
        # Long text last
        event.update({
            "tool_calls": json.dumps(_safe(tool_calls), ensure_ascii=False) if tool_calls else None,
            "system_prompt": next(filter(None, systems), None),
            # Every request repeats the whole conversation, so the newest user message is the prompt
            "input_prompt": next(filter(None, reversed(users)), None),
            "output_text": output_text,
            "standard_logging_object": _safe(slo),
        })
        # A JSON null would be indexed as the text "null"
        return {k: v for k, v in event.items() if v not in (None, "")}


proxy_handler_instance = SplunkHECHandler()
