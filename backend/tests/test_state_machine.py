"""状态机：逐一检查所有 (状态, 操作) 组合。

EXPECTED 按设计文档 5.3 节独立写出，不引用实现里的表，防止两边一起写错。
"""

import itertools

import pytest

from app.modules.ticket.models import TicketAction as A
from app.modules.ticket.models import TicketStatus as S
from app.modules.ticket.state_machine import (
    TERMINAL_STATUSES,
    IllegalTransitionError,
    Performer,
    allowed_actions,
    resolve,
)

EXPECTED: dict[tuple[S, A], tuple[S, Performer]] = {
    (S.REPORTED, A.DISPATCH): (S.ACCEPTED, Performer.DISPATCHER),
    (S.REPORTED, A.REJECT): (S.REJECTED, Performer.DISPATCHER),
    (S.REPORTED, A.WITHDRAW): (S.WITHDRAWN, Performer.REPORTER),
    (S.ACCEPTED, A.ACCEPT): (S.PROCESSING, Performer.HANDLER),
    (S.ACCEPTED, A.RETURN): (S.REPORTED, Performer.HANDLER),
    (S.ACCEPTED, A.REASSIGN): (S.ACCEPTED, Performer.DISPATCHER),
    (S.PROCESSING, A.RESOLVE): (S.PENDING_FEEDBACK, Performer.HANDLER),
    (S.PENDING_FEEDBACK, A.RATE): (S.ARCHIVED, Performer.REPORTER),
    (S.PENDING_FEEDBACK, A.REDO): (S.PROCESSING, Performer.REPORTER),
    (S.PENDING_FEEDBACK, A.AUTO_ARCHIVE): (S.ARCHIVED, Performer.SYSTEM),
    # 不改变状态的操作
    (S.REPORTED, A.SUPPLEMENT): (S.REPORTED, Performer.REPORTER),
    (S.ACCEPTED, A.SUPPLEMENT): (S.ACCEPTED, Performer.REPORTER),
    (S.PROCESSING, A.SUPPLEMENT): (S.PROCESSING, Performer.REPORTER),
    (S.REPORTED, A.CHANGE_CATEGORY): (S.REPORTED, Performer.DISPATCHER),
    (S.ACCEPTED, A.CHANGE_CATEGORY): (S.ACCEPTED, Performer.DISPATCHER),
}

ALL = list(itertools.product(S, A))


@pytest.mark.parametrize(("status", "action"), [c for c in ALL if c in EXPECTED])
def test_legal(status, action):
    assert resolve(status, action) == EXPECTED[(status, action)]


@pytest.mark.parametrize(("status", "action"), [c for c in ALL if c not in EXPECTED])
def test_illegal(status, action):
    with pytest.raises(IllegalTransitionError) as exc_info:
        resolve(status, action)
    assert exc_info.value.status_code == 409
    assert exc_info.value.details == {"status": status.value, "action": action.value}


def test_submit_is_never_a_transition():
    """提交只用于创建工单，不能对已有工单执行。"""
    for status in S:
        with pytest.raises(IllegalTransitionError):
            resolve(status, A.SUBMIT)


@pytest.mark.parametrize("status", sorted(TERMINAL_STATUSES))
def test_terminal_statuses_have_no_actions(status):
    assert allowed_actions(status) == set()


def test_allowed_actions():
    assert allowed_actions(S.REPORTED) == {
        A.DISPATCH, A.REJECT, A.WITHDRAW, A.SUPPLEMENT, A.CHANGE_CATEGORY,
    }  # fmt: skip
    assert allowed_actions(S.PENDING_FEEDBACK) == {A.RATE, A.REDO, A.AUTO_ARCHIVE}
