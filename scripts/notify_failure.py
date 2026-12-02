"""Email the owner when a workflow run fails. Called from an `if: failure()` step."""
import json, os, smtplib, sys
from email.mime.text import MIMEText

user = os.environ.get("GMAIL_USER") or ""
pw = os.environ.get("GMAIL_APP_PASS") or ""
to = os.environ.get("ALERT_TO") or user
if not (user and pw and to):
    print("notify_failure: mail settings missing, nothing sent"); sys.exit(0)

repo = os.environ.get("GITHUB_REPOSITORY", "")
run_id = os.environ.get("GITHUB_RUN_ID", "")
wf = os.environ.get("GITHUB_WORKFLOW", "workflow")
url = f"https://github.com/{repo}/actions/runs/{run_id}"

failed = []
try:
    for sid, st in json.loads(os.environ.get("STEPS_JSON") or "{}").items():
        if st.get("conclusion") == "failure":
            failed.append(sid.replace("_", " "))
except Exception as e:
    print("notify_failure: could not read step list:", type(e).__name__)

step = ", ".join(failed) if failed else "(step not identified)"
body = (f"The \"{wf}\" run failed.\n\n"
        f"Failed step: {step}\n"
        f"Run: {url}\n\n"
        "Until this is fixed the dashboard may not be updating. "
        "Later runs will send this email again if they also fail.")
msg = MIMEText(body)
msg["Subject"] = f"[Earnings Intelligence] {wf} FAILED - {step}"
msg["From"] = user
msg["To"] = to
with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
    s.login(user, pw)
    s.sendmail(user, [a.strip() for a in to.split(",") if a.strip()], msg.as_string())
print("notify_failure: sent")
