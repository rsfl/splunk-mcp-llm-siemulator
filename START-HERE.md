# Start SIEMulator on Windows

1. Start Docker Desktop.
2. Read the [Splunk General Terms](https://www.splunk.com/en_us/legal/splunk-general-terms.html). The default image is Splunk 10.6.2; its container requires explicit acceptance of the current terms.
3. Run `quick-start.bat`, or open PowerShell in this directory and run:

   ```powershell
   .\start-raw-hec-lab.ps1
   ```

The script asks you to type `accept` for the Splunk terms if `.env` does not already contain the acceptance flag. It creates a private `.env` with unique local credentials if one does not exist. It then starts the containers, installs Splunk indexes and TAs, pulls `llama3.2`, and validates HEC. The first run downloads several large images and the model, so it can take time.

If you want to choose credentials, copy `.env.example` to `.env`, replace every placeholder, and set `SPLUNK_GENERAL_TERMS=--accept-sgt-current-at-splunk-com` after accepting the terms. Keep `.env` private. Existing `.env` values are never replaced by the start script.

Open [Splunk Web](http://localhost:8000) and sign in as `admin` with `SPLUNK_PASSWORD` from `.env`. All published lab ports are bound to localhost. The HEC endpoint is `http://localhost:8088`.

To repeat the ingestion check:

```powershell
.\validate-raw-hec.ps1
.\seed-mcp-index.ps1
```

Then search Splunk for:

```spl
index=ollama OR index=mcp OR index=llmgateway | stats count by index, sourcetype
```

For architecture, test suites, and troubleshooting, see [README.md](README.md).
