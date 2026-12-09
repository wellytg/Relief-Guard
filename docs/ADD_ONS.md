# Adding ReliefGuard to Other Services

ReliefGuard's checks are plain Python modules in `core/`. The web app is one front end; other services can use the same checks.

## 1. JSON API (built in)

The running app exposes one stable endpoint, `/check_message`:

```python
from gradio_client import Client

client = Client("https://<your-reliefguard-url>/")
result = client.predict(
    "FEMA help line: call 405-555-0142 to confirm your payment details.",  # message text
    "",          # optional link
    "Not sure",  # is the sender in your contacts? Yes / No / Not sure
    api_name="/check_message",
)
# {"assessed": true, "score": 30, "verdict": "SCAM", "scam_types": [...],
#  "next_steps": [...], "signals": [...], "recommendation": "...", "report_links": [...]}
```

The same endpoint works from JavaScript (`@gradio/client`) or plain HTTP (see the app's "Use via API" link). The message text is not stored. Personal details are removed before the model sees it.

## 2. Embed the full page

A community, shelter or charity site can show the scanner and map in an iframe:

```html
<iframe src="https://<your-reliefguard-url>/" width="100%" height="900" style="border:0"></iframe>
```

## 3. Ideas for later (not built)

- **SMS and WhatsApp:** a gateway (for example Twilio) forwards a text to `/check_message` and replies with the verdict and next steps. This helps people with no data connection.
- **Browser or messaging add-on:** a "check with ReliefGuard" share action that sends a message to the endpoint.
- **Shared scam reports:** replace the simulated `data/scam_archive.json` with a moderated database fed by the coordinator tab and official reports.
