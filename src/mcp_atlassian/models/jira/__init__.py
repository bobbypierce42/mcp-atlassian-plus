"""
Jira data models for the MCP Atlassian integration.

This package provides Pydantic models for Jira API data structures,
organized by entity type for better maintainability and clarity.
"""

from .agile import JiraBoard, JiraSprint
from .board_settings import (
    JiraBoardConfiguration,
    JiraBoardFeatures,
    JiraBoardSettings,
)
from .comment import JiraComment
from .common import (
    JiraAttachment,
    JiraIssueType,
    JiraPriority,
    JiraResolution,
    JiraStatus,
    JiraStatusCategory,
    JiraTimetracking,
    JiraUser,
)
from .field_option import FieldContext, FieldOption
from .forms import ProFormaForm, ProFormaFormField, ProFormaFormState
from .issue import JiraIssue
from .link import (
    JiraIssueLink,
    JiraIssueLinkType,
    JiraLinkedIssue,
    JiraLinkedIssueFields,
)
from .metrics import (
    IssueDatesBatchResponse,
    IssueDatesResponse,
    StatusChangeEntry,
    StatusTimeSummary,
)
from .project import JiraProject
from .project_administration import JiraProjectAdministration, JiraProjectFeatures
from .queue import (
    JiraQueue,
    JiraQueueIssuesResult,
    JiraServiceDesk,
    JiraServiceDeskQueuesResult,
)
from .request import (
    JiraCustomerRequest,
    JiraRequestType,
    JiraRequestTypeField,
    JiraRequestTypeFieldsResult,
    JiraRequestTypesResult,
)
from .search import JiraSearchResult
from .sla import (
    CycleTimeMetric,
    DueDateComplianceMetric,
    FirstResponseTimeMetric,
    IssueSLABatchResponse,
    IssueSLAMetrics,
    IssueSLAResponse,
    LeadTimeMetric,
    ResolutionTimeMetric,
    TimeInStatusEntry,
    TimeInStatusMetric,
    WorkingHoursConfig,
)
from .status_administration import JiraStatusDefinition, JiraStatusSearchPage
from .workflow import JiraTransition
from .workflow_admin import (
    JiraWorkflowCapabilities,
    JiraWorkflowDefinition,
    JiraWorkflowReadResponse,
    JiraWorkflowUpdateResponse,
    JiraWorkflowValidationResult,
)
from .workflow_scheme import JiraWorkflowScheme
from .worklog import JiraWorklog

__all__ = [
    # Field option models
    "FieldContext",
    "FieldOption",
    # Common models
    "JiraUser",
    "JiraStatusCategory",
    "JiraStatus",
    "JiraIssueType",
    "JiraPriority",
    "JiraAttachment",
    "JiraResolution",
    "JiraTimetracking",
    # Entity-specific models
    "JiraComment",
    "JiraWorklog",
    "JiraProject",
    "JiraTransition",
    "JiraWorkflowDefinition",
    "JiraWorkflowReadResponse",
    "JiraWorkflowUpdateResponse",
    "JiraWorkflowCapabilities",
    "JiraWorkflowValidationResult",
    "JiraWorkflowScheme",
    "JiraBoard",
    "JiraBoardSettings",
    "JiraBoardConfiguration",
    "JiraBoardFeatures",
    "JiraSprint",
    "JiraProjectAdministration",
    "JiraProjectFeatures",
    "JiraStatusDefinition",
    "JiraStatusSearchPage",
    "JiraIssue",
    "JiraSearchResult",
    "JiraServiceDesk",
    "JiraQueue",
    "JiraServiceDeskQueuesResult",
    "JiraQueueIssuesResult",
    "JiraRequestType",
    "JiraRequestTypesResult",
    "JiraRequestTypeField",
    "JiraRequestTypeFieldsResult",
    "JiraCustomerRequest",
    "JiraIssueLinkType",
    "JiraIssueLink",
    "JiraLinkedIssue",
    "JiraLinkedIssueFields",
    # ProForma models
    "ProFormaForm",
    "ProFormaFormField",
    "ProFormaFormState",
    # Metrics models
    "IssueDatesResponse",
    "IssueDatesBatchResponse",
    "StatusChangeEntry",
    "StatusTimeSummary",
    # SLA models
    "IssueSLAResponse",
    "IssueSLABatchResponse",
    "IssueSLAMetrics",
    "CycleTimeMetric",
    "LeadTimeMetric",
    "TimeInStatusEntry",
    "TimeInStatusMetric",
    "DueDateComplianceMetric",
    "ResolutionTimeMetric",
    "FirstResponseTimeMetric",
    "WorkingHoursConfig",
]
