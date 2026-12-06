"""FastAPI 入口：给前端与模板侧取变量。

`GET /api/v1/events/{event_id}/context`
  - 200：变量 dict（含 missing_fields / truncated_fields / degraded_sources）
  - 404：活动不存在或已软删除
  - 500：变量契约被破坏（例如出现会员企业名）——这是代码缺陷，必须暴露而不是掩盖

`GET /healthz`：存活探针，不依赖上游（上游抖动不影响本服务存活）。
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from .event_context.errors import (
    CompanyNameLeakError,
    EventContextError,
    EventNotFoundError,
    IntegrationError,
)
from .runtime import get_builder

app = FastAPI(
    title="会员空间平台 · 活动上下文组装器",
    version="1.0.0",
    description="把活动、报名、CRM 标签组装成方案与文案模板可用的变量，费用文字只透传不重算。",
)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/events/{event_id}/context")
def event_context(event_id: str, request: Request) -> JSONResponse:
    builder = getattr(request.app.state, "builder", None) or get_builder()
    try:
        payload = builder.build(event_id)
    except EventNotFoundError:
        raise HTTPException(
            status_code=404,
            detail={"error_code": "EVENT_NOT_FOUND", "message": "活动不存在或已删除"},
        ) from None
    except IntegrationError as exc:
        # 上游 404 已在客户端转成 EventNotFoundError；其余上游异常在组装器里降级为缺失，
        # 走到这里说明连活动详情都拿不到，按 502 暴露给调用方重试。
        raise HTTPException(
            status_code=502,
            detail={"error_code": "UPSTREAM_UNAVAILABLE", "message": exc.detail},
        ) from None
    except CompanyNameLeakError as exc:
        raise HTTPException(
            status_code=500,
            detail={"error_code": "CONTEXT_CONTRACT_VIOLATION", "message": str(exc)},
        ) from None
    except EventContextError as exc:  # 兜底：组装器内部错误不吞掉
        raise HTTPException(
            status_code=500,
            detail={"error_code": "CONTEXT_BUILD_FAILED", "message": str(exc)},
        ) from None
    return JSONResponse(payload)
