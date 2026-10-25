"""Service 层统一导出。

按特性分组导入并 re-export，便于 router 层 ``from app.services import X``。
"""

# ── 阶段 2 新增服务（production-grade optimization） ──
from app.services.assertion_runner import (
    AssertionResult,
    AssertionRunner,
)
from app.services.diff import (
    DiffOp,
    JSONDiffer,
)
from app.services.diff import (
    diff as json_diff,
)
from app.services.health import (
    ComponentStatus,
    HealthChecker,
)
from app.services.idempotency import (
    IdempotencyError,
    IdempotencyStore,
)
from app.services.idempotency import (
    default_store as default_idempotency_store,
)
from app.services.json_schema_validator import (
    JSONSchemaError,
    JSONSchemaValidator,
    ValidationError,
    ValidationResult,
)
from app.services.json_schema_validator import (
    validate as schema_validate,
)
from app.services.jsonpath import (
    JSONPathError,
    JSONPathService,
)
from app.services.jsonpath import (
    extract as jsonpath_extract,
)
from app.services.jsonpath import (
    set_value as jsonpath_set_value,
)
from app.services.metrics import (
    Alert,
    MetricsCollector,
    MetricsError,
    PercentileResult,
    SlowRequest,
)
from app.services.mock_engine import (
    MockEngineError,
    MockScenario,
    SmartMockEngine,
    get_default_engine,
)
from app.services.notifier import (
    BaseNotifier,
    CustomWebhookNotifier,
    DingTalkNotifier,
    EmailNotifier,
    FeishuNotifier,
    NotifierDispatcher,
    NotifierError,
    SendResult,
    SlackNotifier,
    WeChatNotifier,
)
from app.services.scheduler import (
    InvalidCronError,
    InvalidTimezoneError,
    JobInfo,
    JobNotFoundError,
    SchedulerError,
    SchedulerService,
)
from app.services.stream import (
    StreamError,
    StreamProcessor,
    StreamSizeLimitExceeded,
)
from app.services.template import (
    DEFAULT_TEMPLATES,
    TemplateEngine,
    TemplateError,
)
from app.services.template import (
    render as template_render,
)
from app.services.test_runner import (
    PlanNotFoundError,
    StepResult,
    TestReport,
    TestRunner,
    TestRunnerError,
)
from app.services.trace import (
    TraceContext,
)
from app.services.trace import (
    default_context as default_trace_context,
)
from app.services.variable_resolver import (
    CryptoError,
    VariableResolver,
    VariableResolverError,
    generate_key,
)
from app.services.variable_resolver import (
    decrypt as var_decrypt,
)
from app.services.variable_resolver import (
    encrypt as var_encrypt,
)

__all__ = [
    "DEFAULT_TEMPLATES",
    "Alert",
    "AssertionResult",
    # assertion_runner
    "AssertionRunner",
    "BaseNotifier",
    "ComponentStatus",
    "CryptoError",
    "CustomWebhookNotifier",
    "DiffOp",
    "DingTalkNotifier",
    "EmailNotifier",
    "FeishuNotifier",
    # health
    "HealthChecker",
    "IdempotencyError",
    # idempotency
    "IdempotencyStore",
    "InvalidCronError",
    "InvalidTimezoneError",
    # diff
    "JSONDiffer",
    "JSONPathError",
    # jsonpath
    "JSONPathService",
    "JSONSchemaError",
    # json_schema_validator
    "JSONSchemaValidator",
    "JobInfo",
    "JobNotFoundError",
    # metrics
    "MetricsCollector",
    "MetricsError",
    "MockEngineError",
    "MockScenario",
    # notifier
    "NotifierDispatcher",
    "NotifierError",
    "PercentileResult",
    "PlanNotFoundError",
    "SchedulerError",
    # scheduler
    "SchedulerService",
    "SendResult",
    "SlackNotifier",
    "SlowRequest",
    # mock_engine
    "SmartMockEngine",
    "StepResult",
    "StreamError",
    # stream
    "StreamProcessor",
    "StreamSizeLimitExceeded",
    # template
    "TemplateEngine",
    "TemplateError",
    "TestReport",
    # test_runner
    "TestRunner",
    "TestRunnerError",
    # trace
    "TraceContext",
    "ValidationError",
    "ValidationResult",
    # variable_resolver
    "VariableResolver",
    "VariableResolverError",
    "WeChatNotifier",
    "default_idempotency_store",
    "default_trace_context",
    "generate_key",
    "get_default_engine",
    "json_diff",
    "jsonpath_extract",
    "jsonpath_set_value",
    "schema_validate",
    "template_render",
    "var_decrypt",
    "var_encrypt",
]
