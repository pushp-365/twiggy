"""Email delivery service for Twiggy Genie signup OTP verification.

Supports:
  1. Brevo HTTP API (recommended on Render without a custom domain — 300 free emails/day to ANY recipient):
     BREVO_API_KEY, BREVO_SENDER_EMAIL, optional BREVO_SENDER_NAME
  2. Resend HTTP API (recommended on Render with a verified custom domain):
     RESEND_API_KEY, RESEND_FROM_EMAIL
  3. Standard SMTP (best for local/self-hosted hosts where SMTP ports are open):
     SMTP_HOST, SMTP_PORT (587), SMTP_USERNAME, SMTP_PASSWORD, SMTP_FROM_EMAIL, SMTP_USE_TLS (true)

If neither is configured:
  - By default returns HTTP 503 so fake/unverified emails are NEVER silently accepted.
  - Set OTP_DEV_CONSOLE_FALLBACK=true explicitly in local development to print OTPs to logs.
"""

import logging
import os
import smtplib
from email.message import EmailMessage

import httpx
from fastapi import HTTPException

logger = logging.getLogger(__name__)


def _build_otp_bodies(otp: str, ttl_minutes: int) -> tuple[str, str, str]:
    subject = f"{otp} is your Twiggy Genie verification code"
    text_body = (
        f"Your Twiggy Genie email verification code is: {otp}\n\n"
        f"This code expires in {ttl_minutes} minutes.\n"
        "If you did not try to create an account, you can safely ignore this email."
    )
    html_body = f"""
    <div style="font-family:Arial,sans-serif;max-width:480px;margin:0 auto;padding:28px;background:#fff8ed;border-radius:16px;border:1px solid #f0e2d0;color:#29251f;">
      <div style="font-size:22px;font-weight:800;margin-bottom:16px;">twiggy<span style="color:#f97316;">.</span></div>
      <h2 style="margin:0 0 8px;font-size:20px;">Verify your email address</h2>
      <p style="margin:0 0 20px;color:#6e6255;font-size:14px;line-height:1.5;">
        Enter this 6-digit code to finish creating your Twiggy Genie account.
      </p>
      <div style="background:#ffffff;border:2px dashed #f97316;border-radius:12px;padding:18px;text-align:center;font-size:32px;font-weight:800;letter-spacing:8px;color:#f97316;margin-bottom:20px;">
        {otp}
      </div>
      <p style="margin:0;color:#8c7d6e;font-size:12px;line-height:1.5;">
        This code expires in <strong>{ttl_minutes} minutes</strong>. Never share it with anyone.<br/>
        If you didn't request this, you can safely ignore this email.
      </p>
    </div>
    """
    return subject, text_body, html_body


def send_otp_email(recipient: str, otp: str, ttl_minutes: int = 10) -> str:
    """Send a 6-digit verification OTP email. Returns delivery channel name."""
    subject, text_body, html_body = _build_otp_bodies(otp, ttl_minutes)

    # 1. Brevo HTTP API (works on Render free tier & sends to ANY email without a custom domain)
    brevo_key = os.getenv("BREVO_API_KEY", "").strip()
    brevo_sender_email = os.getenv("BREVO_SENDER_EMAIL", "").strip()
    if brevo_key and brevo_sender_email:
        brevo_sender_name = os.getenv("BREVO_SENDER_NAME", "Twiggy Genie").strip() or "Twiggy Genie"
        try:
            resp = httpx.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "api-key": brevo_key,
                    "accept": "application/json",
                    "content-type": "application/json",
                },
                json={
                    "sender": {"name": brevo_sender_name, "email": brevo_sender_email},
                    "to": [{"email": recipient}],
                    "subject": subject,
                    "textContent": text_body,
                    "htmlContent": html_body,
                },
                timeout=15,
            )
            if resp.status_code >= 400:
                logger.error("Brevo email error (%s): %s", resp.status_code, resp.text[:300])
                detail = "Could not send verification email right now. Please try again shortly."
                try:
                    provider_msg = str((resp.json() or {}).get("message") or "").strip()
                except Exception:
                    provider_msg = ""
                if resp.status_code == 401:
                    detail = "Email service rejected the API key. Check BREVO_API_KEY on the server."
                elif provider_msg:
                    detail = f"Email delivery failed: {provider_msg[:200]}"
                raise HTTPException(status_code=502, detail=detail)
            return "brevo"
        except httpx.HTTPError as exc:
            logger.exception("Brevo network error: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="Email service is temporarily unreachable. Please try again.",
            ) from exc

    # 2. Resend HTTP API (best for Render/cloud hosts with a verified domain)
    resend_key = os.getenv("RESEND_API_KEY", "").strip()
    if resend_key:
        from_addr = os.getenv("RESEND_FROM_EMAIL", "Twiggy Genie <onboarding@resend.dev>").strip()
        try:
            resp = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {resend_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": from_addr,
                    "to": [recipient],
                    "subject": subject,
                    "text": text_body,
                    "html": html_body,
                },
                timeout=15,
            )
            if resp.status_code >= 400:
                logger.error("Resend email error (%s): %s", resp.status_code, resp.text[:300])
                detail = "Could not send verification email right now. Please try again shortly."
                try:
                    provider_msg = str((resp.json() or {}).get("message") or "").strip()
                except Exception:
                    provider_msg = ""
                if resp.status_code == 401:
                    detail = "Email service rejected the API key. Check RESEND_API_KEY on the server."
                elif provider_msg:
                    detail = f"Email delivery failed: {provider_msg[:200]}"
                raise HTTPException(status_code=502, detail=detail)
            return "resend"
        except httpx.HTTPError as exc:
            logger.exception("Resend network error: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="Email service is temporarily unreachable. Please try again.",
            ) from exc

    # 3. Standard SMTP (Gmail App Password, Brevo, SendGrid, etc.)
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_user = os.getenv("SMTP_USERNAME", "").strip()
    smtp_pass = os.getenv("SMTP_PASSWORD", "").strip()
    if smtp_host and smtp_user and smtp_pass:
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        use_tls = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
        from_addr = os.getenv("SMTP_FROM_EMAIL", smtp_user).strip()

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = from_addr
        msg["To"] = recipient
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        try:
            if smtp_port == 465:
                with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
                    server.login(smtp_user, smtp_pass)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                    if use_tls:
                        server.starttls()
                    server.login(smtp_user, smtp_pass)
                    server.send_message(msg)
            return "smtp"
        except Exception as exc:
            logger.exception("SMTP email delivery failed: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="Could not send verification email. Check SMTP settings and try again.",
            ) from exc

    # 4. Explicit local-development console fallback only (NEVER enabled by default)
    if os.getenv("OTP_DEV_CONSOLE_FALLBACK", "false").lower() == "true":
        logger.warning("[DEV OTP FALLBACK] Verification OTP for %s: %s (expires in %sm)", recipient, otp, ttl_minutes)
        print(f"\n[DEV OTP] Email: {recipient} | Code: {otp} (expires in {ttl_minutes} min)\n", flush=True)
        return "dev_console"

    raise HTTPException(
        status_code=503,
        detail=(
            "Email verification service is not configured on the server. "
            "Set BREVO_API_KEY+BREVO_SENDER_EMAIL, RESEND_API_KEY, or SMTP_HOST/SMTP_USERNAME/SMTP_PASSWORD in backend environment variables."
        ),
    )
