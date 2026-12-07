"""工单状态机：合法流转表（设计文档 5.3 节）。

这里只回答"某状态下能否执行某操作、执行后变成什么状态"，是纯数据和纯函数。
谁能执行（角色、本部门、本人）由 service 层检查。
"""

from enum import StrEnum

from app.core.errors import ConflictError
from app.modules.ticket.models import TicketAction as A
from app.modules.ticket.models import TicketStatus as S


class Performer(StrEnum):
    """操作角色。"""

    REPORTER = "reporter"  # 上报人本人
    DISPATCHER = "dispatcher"  # 调度员
    HANDLER = "handler"  # 本部门处置人员 / 接单的处置人员
    SYSTEM = "system"  # 系统定时任务


# (当前状态, 操作) -> (下一状态, 操作角色)
TRANSITIONS: dict[tuple[S, A], tuple[S, Performer]] = {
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
}

# 不改变状态、但记入时间轴的操作：操作 -> (允许的状态, 操作角色)
NON_TRANSITION_ACTIONS: dict[A, tuple[frozenset[S], Performer]] = {
    # 追加补充材料：已上报、已受理、处置中
    A.SUPPLEMENT: (frozenset({S.REPORTED, S.ACCEPTED, S.PROCESSING}), Performer.REPORTER),
    # 修正隐患类型：处置人员接单前
    A.CHANGE_CATEGORY: (frozenset({S.REPORTED, S.ACCEPTED}), Performer.DISPATCHER),
}

# 提交上报创建工单时的初始状态
INITIAL_STATUS = S.REPORTED

TERMINAL_STATUSES = frozenset({S.ARCHIVED, S.REJECTED, S.WITHDRAWN})


class IllegalTransitionError(ConflictError):
    code = "ILLEGAL_TRANSITION"
    message = "工单当前状态不允许此操作"


def resolve(current: S, action: A) -> tuple[S, Performer]:
    """返回 (执行后的状态, 操作角色)；不合法时抛 IllegalTransitionError。"""
    if (current, action) in TRANSITIONS:
        return TRANSITIONS[(current, action)]
    if action in NON_TRANSITION_ACTIONS:
        allowed, performer = NON_TRANSITION_ACTIONS[action]
        if current in allowed:
            return current, performer
    raise IllegalTransitionError(
        details={"status": current.value, "action": action.value},
    )


def allowed_actions(current: S) -> set[A]:
    """当前状态下可执行的操作（前端据此显示按钮；权限仍需另行判断）。"""
    actions = {a for (s, a) in TRANSITIONS if s == current}
    actions |= {a for a, (states, _) in NON_TRANSITION_ACTIONS.items() if current in states}
    return actions
