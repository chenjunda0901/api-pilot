"""测试环境配置：必须在导入 app 之前注入环境变量。"""

import os

os.environ.setdefault("API_PILOT_SECRET_KEY", "ci-test-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./data/api_pilot_test.db")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("MOCK_ECOMMERCE_ENABLED", "false")
# 集成测试每个模块注册独立用户，全量运行时会撞默认限流（注册 5/分钟、登录 10/分钟）；
# 仅测试环境放宽，生产默认值不变。
os.environ.setdefault("RATE_LIMIT_REGISTER", "100/minute")
os.environ.setdefault("RATE_LIMIT_LOGIN", "100/minute")

os.makedirs("data", exist_ok=True)
