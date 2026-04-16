"""
Email service for sending magic link emails.
"""
import logging
from typing import Optional
import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class EmailService:
    """Service for sending emails."""
    
    def __init__(self):
        self.smtp_host = settings.smtp_host
        self.smtp_port = settings.smtp_port
        self.smtp_user = settings.smtp_user
        self.smtp_password = settings.smtp_password
        self.from_email = settings.email_from
    
    async def send_magic_link(
        self,
        to_email: str,
        candidate_name: str,
        magic_link: str,
        position: Optional[str] = None
    ) -> bool:
        """
        Send interview magic link to candidate.
        
        Args:
            to_email: Candidate email address
            candidate_name: Candidate's name
            magic_link: Full magic link URL
            position: Job position (optional)
        
        Returns:
            True if email sent successfully
        """
        subject = "Your Interview Link - AI Interview System"
        
        # Build HTML content
        html_content = self._build_magic_link_email(
            candidate_name=candidate_name,
            magic_link=magic_link,
            position=position
        )
        
        # Build plain text fallback
        text_content = f"""
Hello {candidate_name},

You have been invited to complete an interview.

Click the link below to start your interview:
{magic_link}

This link is valid for {settings.magic_link_expiry_hours} hours.

Important:
- Ensure you have a working microphone
- Find a quiet place with good internet connection
- The interview will take approximately 20-30 minutes
- You cannot retake the interview once started

Good luck!

Best regards,
HR Team
        """
        
        return await self._send_email(
            to_email=to_email,
            subject=subject,
            html_content=html_content,
            text_content=text_content
        )
    
    def _build_magic_link_email(
        self,
        candidate_name: str,
        magic_link: str,
        position: Optional[str] = None
    ) -> str:
        """Build HTML email content."""
        position_text = f" for the <strong>{position}</strong> position" if position else ""
        
        return f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 30px; border-radius: 10px 10px 0 0;">
        <h1 style="color: white; margin: 0; text-align: center;">AI Interview System</h1>
    </div>
    
    <div style="background: #f9f9f9; padding: 30px; border: 1px solid #ddd; border-top: none;">
        <h2 style="color: #333;">Hello {candidate_name},</h2>
        
        <p>You have been invited to complete an interview{position_text}.</p>
        
        <div style="text-align: center; margin: 30px 0;">
            <a href="{magic_link}" 
               style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
                      color: white; 
                      padding: 15px 40px; 
                      text-decoration: none; 
                      border-radius: 5px; 
                      font-weight: bold;
                      display: inline-block;">
                Start Interview
            </a>
        </div>
        
        <p style="color: #666; font-size: 14px;">
            This link is valid for <strong>{settings.magic_link_expiry_hours} hours</strong>.
        </p>
        
        <div style="background: #fff3cd; border: 1px solid #ffc107; padding: 15px; border-radius: 5px; margin: 20px 0;">
            <strong>⚠️ Important:</strong>
            <ul style="margin: 10px 0; padding-left: 20px;">
                <li>Ensure you have a working microphone</li>
                <li>Find a quiet place with good internet</li>
                <li>The interview takes approximately 20-30 minutes</li>
                <li>You cannot retake the interview once started</li>
            </ul>
        </div>
        
        <p>Good luck!</p>
        
        <p style="color: #666;">
            Best regards,<br>
            <strong>HR Team</strong>
        </p>
    </div>
    
    <div style="background: #333; color: #999; padding: 15px; text-align: center; border-radius: 0 0 10px 10px; font-size: 12px;">
        <p style="margin: 0;">This is an automated email. Please do not reply.</p>
    </div>
</body>
</html>
        """
    
    async def _send_email(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str
    ) -> bool:
        """Send email via SMTP."""
        try:
            # Create message
            message = MIMEMultipart("alternative")
            message["Subject"] = subject
            message["From"] = self.from_email
            message["To"] = to_email
            
            # Attach parts
            message.attach(MIMEText(text_content, "plain"))
            message.attach(MIMEText(html_content, "html"))
            
            # Send email
            await aiosmtplib.send(
                message,
                hostname=self.smtp_host,
                port=self.smtp_port,
                username=self.smtp_user,
                password=self.smtp_password,
                start_tls=True
            )
            
            logger.info(f"Email sent successfully to: {to_email}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send email to {to_email}: {e}")
            return False
    
    async def send_interview_complete(
        self,
        to_email: str,
        candidate_name: str
    ) -> bool:
        """Send interview completion confirmation."""
        subject = "Interview Completed - Thank You!"
        
        html_content = f"""
<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
    <h2>Thank You, {candidate_name}!</h2>
    <p>Your interview has been successfully completed.</p>
    <p>Our team will review your responses and get back to you soon.</p>
    <p>Best regards,<br>HR Team</p>
</body>
</html>
        """
        
        text_content = f"""
Thank You, {candidate_name}!

Your interview has been successfully completed.
Our team will review your responses and get back to you soon.

Best regards,
HR Team
        """
        
        return await self._send_email(
            to_email=to_email,
            subject=subject,
            html_content=html_content,
            text_content=text_content
        )


# Singleton instance
_email_service: Optional[EmailService] = None


def get_email_service() -> EmailService:
    """Get singleton EmailService instance."""
    global _email_service
    
    if _email_service is None:
        _email_service = EmailService()
    
    return _email_service
