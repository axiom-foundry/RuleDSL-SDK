# Try RuleDSL with MCP

**[Open the one-cent demo →](https://axiom-foundry.github.io/RuleDSL-SDK/mcp/)**

Compare five recorded decisions in your browser. No installation or sign-in.

Can we buy a printer? The supplier is approved, funds are available and no manual check is required.

| Price | RuleDSL decision | Why |
| --- | --- | --- |
| $5,000.00 | **ALLOW** | The price is within the limit. |
| $5,000.01 | **REVIEW** | One extra cent requires human review. |

## Run it locally

You'll need 64-bit Python 3.11 or newer with venv, internet access and an x86-64 Windows or Linux computer. No AI account is needed.

1. [Download the SDK examples (ZIP)](https://github.com/axiom-foundry/RuleDSL-SDK/archive/refs/heads/main.zip) and extract them.
2. Open a terminal in **RuleDSL-SDK-main**, the folder containing `examples` and `Tools`.
3. Paste the three lines for your system. They install the Python package in `.venv` and run the demo. It downloads and verifies the v1.1.1 engine automatically.

**Windows · PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install "ruledsl[mcp]==1.2.1" -c Tools/ci/constraints-mcp-2.0.0.txt
.\.venv\Scripts\python.exe examples/mcp_usd/demo.py
```

**Linux · Terminal**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install "ruledsl[mcp]==1.2.1" -c Tools/ci/constraints-mcp-2.0.0.txt
.venv/bin/python examples/mcp_usd/demo.py
```

Look for **`5/5 decisions matched the preview.`** The local MCP server evaluated the five sample requests. No orders were placed.

## Try it with your AI assistant

If your client uses `mcpServers`, copy the `ruledsl_usd` entry from `.venv/ruledsl-usd/client.json` into its MCP settings. Keep your existing entries. Restart the client and ask it to run this example.

```text
Can we buy a $5,000.00 printer? What changes at $5,000.01?
The supplier is approved. We have the budget. No manual check is required.
Use ruledsl_usd to call evaluate_case twice with purchase_approval,
whole US cents and now_utc_ms 1700000000000. Show both decisions
and reasons. Do not place an order.
```

MCP is in early access. Use sample data. The server logs successful evaluations locally.

[Use your own rules, configure a client or troubleshoot](mcp_reference.md) · [Evaluation license](../LICENSE)
