import asyncio
from collections import deque
from time import monotonic

from astrbot.api import logger
from astrbot.api.message_components import At
from astrbot.api.platform import Platform
from astrbot.api.star import Context, Star


class UserBlacklistPlugin(Star):
    def __init__(self, context: Context, config: dict):
        super().__init__(context)
        self.blocked_users = {
            str(uid).strip()
            for uid in config.get("blocked_user_ids", [])
            if str(uid).strip()
        }
        self._guard = None
        self._original = None
        self._mentions = {}
        self._last_notice = {}
        self._tasks = set()

    async def _send_notice(self, event):
        try:
            await event.send(event.plain_result("您已被拉黑"))
        except Exception as exc:
            logger.warning("Failed to send blacklist notice: %s", exc)

    def _check_mentions(self, event):
        if not any(
            isinstance(component, At) and str(component.qq) == str(event.get_self_id())
            for component in event.get_messages()
        ):
            return
        key = (
            event.get_self_id(),
            event.unified_msg_origin,
            str(event.get_sender_id()),
        )
        now = monotonic()
        mentions = self._mentions.setdefault(key, deque(maxlen=3))
        while mentions and mentions[0][0] < now - 300:
            mentions.popleft()
        message_id = getattr(event.message_obj, "message_id", None)
        if message_id and any(mid == message_id for _, mid in mentions):
            return
        mentions.append((now, message_id))
        if len(mentions) < 3 or now - self._last_notice.get(key, float("-inf")) < 300:
            return
        self._last_notice[key] = now
        mentions.clear()
        task = asyncio.create_task(self._send_notice(event))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def initialize(self):
        if self._guard is not None:
            return
        original = Platform.commit_event

        def guarded_commit(platform, event):
            # Filter before queuing so commands, follow-ups and context hooks
            # cannot process a blocked sender, regardless of profile settings.
            if (
                event.get_platform_name() == "aiocqhttp"
                and str(event.get_sender_id()).strip() in self.blocked_users
            ):
                self._check_mentions(event)
                return
            return original(platform, event)

        self._original = original
        self._guard = guarded_commit
        Platform.commit_event = guarded_commit
        logger.info("QQ user blacklist enabled (%s users).", len(self.blocked_users))

    async def terminate(self):
        if self._guard is not None and Platform.commit_event is self._guard:
            Platform.commit_event = self._original
        self._guard = None
        self._original = None
        for task in list(self._tasks):
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._mentions.clear()
        self._last_notice.clear()
