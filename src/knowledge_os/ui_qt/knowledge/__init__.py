"""知识库页的公共出口。"""

from .dialogs import NameDialog
from .document import KnowledgeDocument
from .page import KnowledgePage
from .sidebar import KnowledgeSidebar

__all__ = ["KnowledgeDocument", "KnowledgePage", "KnowledgeSidebar", "NameDialog"]
