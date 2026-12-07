"""汇总导入所有模型，让它们注册到 Base.metadata（Alembic 和测试依赖这里）。"""

from app.core.db import Base
from app.modules.account.models import User, UserRole
from app.modules.audit.models import AuditLog
from app.modules.config.models import Building, Category, Department, Floor, Setting
from app.modules.files.models import StoredFile
from app.modules.notification.models import Message, SmsLog
from app.modules.report.models import Report, ReportMedia
from app.modules.ticket.models import Feedback, Ticket, TicketEvent, TicketMedia, TicketNoCounter

__all__ = [
    "AuditLog",
    "Base",
    "Building",
    "Category",
    "Department",
    "Feedback",
    "Floor",
    "Message",
    "Report",
    "ReportMedia",
    "Setting",
    "SmsLog",
    "StoredFile",
    "Ticket",
    "TicketEvent",
    "TicketMedia",
    "TicketNoCounter",
    "User",
    "UserRole",
]
