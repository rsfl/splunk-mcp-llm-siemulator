// Exercise rsfl/splunk-mcp-server against a private local SIEMulator lab.
// Usage: node tests/live_splunk_mcp.mjs <server-checkout> <lab-directory> [SPL]
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const [serverDirectory, labDirectory, query = 'index=_internal | head 1'] = process.argv.slice(2);
if (!serverDirectory || !labDirectory) {
  throw new Error('Provide the upstream server checkout and private lab directory.');
}
const serverFile = resolve(serverDirectory, 'splunk-server.js');
const manifest = JSON.parse(readFileSync(resolve(labDirectory, 'manifest.json'), 'utf8'));
const settings = Object.fromEntries(readFileSync(resolve(labDirectory, '.env'), 'utf8')
  .split(/\r?\n/).filter(line => line && !line.startsWith('#'))
  .map(line => { const at = line.indexOf('='); return [line.slice(0, at), line.slice(at + 1)]; }));
if (!settings.SPLUNK_PASSWORD) throw new Error('Lab SPLUNK_PASSWORD is missing.');

const child = spawn(process.execPath, [serverFile], {
  cwd: resolve(serverDirectory),
  env: {
    ...process.env,
    SPLUNK_HOST: '127.0.0.1',
    SPLUNK_PORT: manifest.ports['8089'],
    SPLUNK_SCHEME: 'https',
    SPLUNK_USERNAME: 'admin',
    SPLUNK_PASSWORD: settings.SPLUNK_PASSWORD,
  },
  stdio: ['pipe', 'pipe', 'pipe'],
});
let nextId = 0;
let pending = new Map();
let buffer = '';
child.stdout.on('data', chunk => {
  buffer += chunk.toString('utf8');
  while (buffer.includes('\n')) {
    const at = buffer.indexOf('\n');
    const line = buffer.slice(0, at);
    buffer = buffer.slice(at + 1);
    if (!line) continue;
    const message = JSON.parse(line);
    const waiter = pending.get(message.id);
    if (waiter) {
      pending.delete(message.id);
      clearTimeout(waiter.timer);
      message.error ? waiter.reject(new Error(message.error.message)) : waiter.resolve(message.result);
    }
  }
});
child.on('exit', code => {
  for (const waiter of pending.values()) waiter.reject(new Error(`MCP server exited ${code}`));
  pending.clear();
});
function call(method, params = {}, timeoutMs = 45000) {
  const id = ++nextId;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error(`${method} timed out`));
    }, timeoutMs);
    pending.set(id, { resolve, reject, timer });
    child.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n');
  });
}
function toolText(result) {
  if (result.isError) throw new Error(result.content?.[0]?.text || 'MCP tool returned an error');
  return result.content?.map(item => item.text || '').join('\n') || '';
}

try {
  await call('initialize', {
    protocolVersion: '2024-11-05', capabilities: {},
    clientInfo: { name: 'siemulator-local-test', version: '1.0.0' },
  });
  child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized', params: {} }) + '\n');
  const tools = await call('tools/list');
  for (const name of ['splunk_test', 'splunk_indexes', 'splunk_search']) {
    if (!tools.tools?.some(tool => tool.name === name)) throw new Error(`Missing MCP tool: ${name}`);
  }
  const connection = toolText(await call('tools/call', { name: 'splunk_test', arguments: {} }));
  if (!connection.includes('Connection is working properly')) throw new Error('Splunk MCP connection test failed');
  const indexes = toolText(await call('tools/call', { name: 'splunk_indexes', arguments: {} }));
  for (const name of ['ollama', 'mcp', 'llmgateway']) {
    if (!indexes.split('\n').includes(name)) throw new Error(`Index missing from MCP server: ${name}`);
  }
  const search = toolText(await call('tools/call', {
    name: 'splunk_search', arguments: { query, earliest_time: '-24h', count: 1 },
  }, 60000));
  if (!/Result Count: [1-9]/.test(search)) throw new Error('MCP search returned no results');
  console.log('PASS: stdio handshake, three tools, Splunk 10 connection, three indexes, and live search');
} finally {
  child.kill();
}
