from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any
from uuid import uuid4


class ApprovalStateError(ValueError):
    """审批请求不存在、已过期或已完成。"""


@dataclass(frozen=True)
class ApprovalRecord:
    """一次待人工确认的敏感工具调用。"""

    approval_id: str
    thread_id: str
    conversation_id: str
    action: str
    tool_name: str
    tool_call_id: str
    device_sn: str
    status: str
    decision: str | None
    created_at: datetime
    expires_at: datetime
    run_id: str = ""
    trace_id: str = ""
    root_span_id: str = ""


class ApprovalStore:
    """保存敏感工具的待审批状态。

    当前项目使用内存实现，与 Agent 的 InMemorySaver 保持一致。
    """

    def __init__(self, ttl_seconds: int = 300):
        self._ttl_seconds = ttl_seconds
        self._records: dict[str, ApprovalRecord] = {}
        self._lock = Lock()

    def register(
        self,
        *,
        thread_id: str,
        conversation_id: str,
        value: dict[str, Any],
        run_id: str = "",
        trace_id: str = "",
        root_span_id: str = "",
    ) -> ApprovalRecord:
        """记录 interrupt 产生的待审批请求。"""
        now = datetime.now(timezone.utc)
        record = ApprovalRecord(
            approval_id=str(uuid4()),
            thread_id=thread_id,
            conversation_id=conversation_id,
            action=str(value.get("action", "sensitive_action")),
            tool_name=str(value.get("tool_name", "")),
            tool_call_id=str(value.get("tool_call_id", "")),
            device_sn=str(value.get("device_sn", "")),
            status="pending",
            decision=None,
            created_at=now,
            expires_at=now + timedelta(seconds=self._ttl_seconds),
            run_id=run_id,
            trace_id=trace_id,
            root_span_id=root_span_id,
        )
        with self._lock:
            self._records[record.approval_id] = record
        return replace(record)

    def get(self, approval_id: str) -> ApprovalRecord | None:
        with self._lock:
            record = self._records.get(approval_id)
            return replace(record) if record else None

    def decide(self, approval_id: str, decision: str, device_sn: str) -> ApprovalRecord:
        """将审批标记为执行中，并保证审批只能被决定一次。"""
        if decision not in {"approve", "reject"}:
            raise ApprovalStateError("审批结果必须是 approve 或 reject")

        with self._lock:
            record = self._records.get(approval_id)
            if record is None:
                raise ApprovalStateError("审批请求不存在")
            if datetime.now(timezone.utc) >= record.expires_at:
                self._records[approval_id] = replace(record, status="expired")
                raise ApprovalStateError("审批请求已过期")
            if record.status != "pending":
                raise ApprovalStateError("审批请求已经处理")
            if device_sn != record.device_sn:
                raise ApprovalStateError("设备序列号与审批请求不匹配")

            updated = replace(
                record,
                status="executing",
                decision=decision,
            )
            self._records[approval_id] = updated
            return replace(updated)

    def finish(self, approval_id: str, *, failed: bool = False) -> None:
        """记录恢复执行后的最终状态。"""
        with self._lock:
            record = self._records.get(approval_id)
            if record is None:
                return
            if record.decision == "reject":
                status = "rejected"
            elif failed:
                status = "failed"
            else:
                status = "completed"
            self._records[approval_id] = replace(record, status=status)

    def clear(self) -> None:
        """测试辅助方法：清空内存审批状态。"""
        with self._lock:
            self._records.clear()


approval_store = ApprovalStore()
