"""邮件通知服务：复用 Resend API 发送通知邮件。"""

import logging

import resend

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_notification_email(to_email: str, subject: str, html_body: str) -> bool:
    """通过 Resend 发送通知邮件。

    Args:
        to_email: 收件人邮箱
        subject: 邮件主题
        html_body: HTML 格式正文

    Returns:
        bool: 是否发送成功
    """
    if not settings.RESEND_API_KEY or not settings.RESEND_EMAIL_FROM:
        logger.warning("Resend API key or from email not configured, skip sending email")
        return False

    try:
        resend.api_key = settings.RESEND_API_KEY
        response = resend.Emails.send(
            {
                "from": settings.RESEND_EMAIL_FROM,
                "to": [to_email],
                "subject": subject,
                "html": html_body,
            }
        )
        logger.info(f"Notification email sent to {to_email}: {response.id}")
        return True
    except Exception as e:
        logger.error(f"Failed to send notification email to {to_email}: {e}")
        return False


def send_task_disabled_email(
    user_email: str,
    task_description: str,
    failure_count: int,
    error_message: str,
) -> bool:
    """发送定时任务因连续认证失败被自动停用的通知邮件。

    Args:
        user_email: 用户邮箱
        task_description: 任务描述（如 "Garmin → COROS"）
        failure_count: 连续失败次数
        error_message: 最后一次错误信息

    Returns:
        bool: 是否发送成功
    """
    html = f"""\
<div style="font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; max-width: 550px; margin: 0 auto; padding: 20px; color: #333333; line-height: 1.6;">
    <div style="padding: 10px 0; border-bottom: 1px solid #eee; margin-bottom: 20px;">
        <span style="font-size: 18px; font-weight: bold; color: #0078d4;">incremental.icu</span>
    </div>
    <p style="font-size: 14px; margin-bottom: 20px;">
        <strong>{user_email}</strong>，你好！
    </p>
    <p style="font-size: 14px;">
        你的定时同步任务 <strong>{task_description}</strong> 已因连续 <strong>{failure_count}</strong> 次认证失败而被自动停用。
    </p>
    <div style="background-color: #fff3cd; border-left: 4px solid #ffc107; padding: 12px; margin: 20px 0; font-size: 13px; color: #856404;">
        可能是对应的平台账号密码已修改，导致认证失败。请前往平台更新密码后，在 incremental.icu 重新启用该任务。
    </div>
    <p style="font-size: 13px; color: #666666; margin-top: 15px;">
        最后一次错误信息：{error_message}
    </p>
    <p style="font-size: 13px; color: #666666; margin-top: 15px;">
        此邮件由系统自动发送，请勿回复。
    </p>
</div>"""

    return send_notification_email(
        to_email=user_email,
        subject="[incremental.icu] 定时同步任务已自动停用",
        html_body=html,
    )
