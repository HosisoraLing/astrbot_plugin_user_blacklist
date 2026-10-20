import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from astrbot.api.message_components import At, AtAll
from astrbot.api.platform import AstrBotMessage, MessageMember, MessageType, Platform
from astrbot.core.platform.platform_metadata import PlatformMetadata
from astrbot.core.platform.sources.aiocqhttp.aiocqhttp_platform_adapter import (
    AiocqhttpAdapter,
)
from data.plugins.astrbot_plugin_user_blacklist.main import UserBlacklistPlugin


class BlacklistTest(unittest.IsolatedAsyncioTestCase):
    async def test_notice_window_and_cooldown(self):
        plugin = UserBlacklistPlugin(None, {"blocked_user_ids": [10001]})
        platform = SimpleNamespace(_event_queue=asyncio.Queue())
        events = []

        async def feed(
            now, session="group-1", sender="10001", components=None, message_id=None
        ):
            event = SimpleNamespace(
                get_platform_name=lambda: "aiocqhttp",
                get_self_id=lambda: "bot",
                get_sender_id=lambda: sender,
                get_messages=lambda: (
                    [At(qq="bot")] if components is None else components
                ),
                unified_msg_origin="default:GroupMessage:" + session,
                message_obj=SimpleNamespace(message_id=message_id or str(len(events))),
                plain_result=lambda text: text,
                send=AsyncMock(),
            )
            events.append(event)
            with patch(
                "data.plugins.astrbot_plugin_user_blacklist.main.monotonic",
                return_value=now,
            ):
                Platform.commit_event(platform, event)
            await asyncio.sleep(0)
            return event

        def notices():
            return sum(event.send.await_count for event in events)

        await plugin.initialize()
        try:
            await feed(0, components=[])
            await feed(10, message_id="one")
            await feed(20, message_id="two")
            await feed(
                21, message_id="two"
            )  # Duplicate delivery is not a third mention.
            await feed(25, components=[At(qq="someone-else"), AtAll()])
            self.assertEqual(notices(), 0)
            third = await feed(40, components=[At(qq="bot"), At(qq="bot")])
            third.send.assert_awaited_once_with("您已被拉黑")
            self.assertTrue(platform._event_queue.empty())
            for now in (50, 60, 70):
                await feed(now)
            self.assertEqual(notices(), 1)  # No repeated notice during the cooldown.
            for now in (371, 380, 390):
                await feed(now)
            self.assertEqual(notices(), 2)
            await feed(400, session="group-2")
            await feed(401, session="group-3")
            await feed(402, session="group-2")
            self.assertEqual(notices(), 2)
            await feed(403, session="group-2")
            self.assertEqual(notices(), 3)
            for now in (500, 650, 801):
                await feed(now, session="group-4")
            self.assertEqual(notices(), 3)  # First mention has expired.
            await feed(802, session="group-4")
            self.assertEqual(notices(), 4)
            for now in (900, 901, 902):
                await feed(now, sender="allowed-user")
            self.assertEqual(notices(), 4)
            self.assertEqual(platform._event_queue.qsize(), 3)
        finally:
            await plugin.terminate()

    async def test_ingress_and_unload(self):
        original = Platform.commit_event
        plugin = UserBlacklistPlugin(None, {"blocked_user_ids": ["10001"]})
        adapter = AiocqhttpAdapter.__new__(AiocqhttpAdapter)
        adapter._event_queue = asyncio.Queue()
        adapter.metadata = PlatformMetadata(
            name="aiocqhttp", description="test", id="regression"
        )
        adapter.bot = None

        def message(sender, kind):
            msg = AstrBotMessage()
            msg.type = kind
            msg.self_id = "regression-bot"
            msg.session_id = "regression-session"
            msg.message_id = "regression-message"
            msg.sender = MessageMember(user_id=str(sender), nickname="test")
            msg.message_str = "/help @bot"
            msg.message = []
            msg.raw_message = {}
            if kind == MessageType.GROUP_MESSAGE:
                msg.group_id = "regression-group"
            return msg

        await plugin.initialize()
        try:
            guard = Platform.commit_event
            await plugin.initialize()
            self.assertIs(Platform.commit_event, guard)
            for kind in (MessageType.FRIEND_MESSAGE, MessageType.GROUP_MESSAGE):
                for sender in ("10001", 10001):
                    await adapter.handle_msg(message(sender, kind))
                    self.assertTrue(adapter._event_queue.empty())
                await adapter.handle_msg(message("other-user", kind))
                self.assertEqual(adapter._event_queue.qsize(), 1)
                adapter._event_queue.get_nowait()
            other_platform_event = SimpleNamespace(
                get_platform_name=lambda: "telegram",
                get_sender_id=lambda: "10001",
            )
            adapter.commit_event(other_platform_event)
            self.assertIs(adapter._event_queue.get_nowait(), other_platform_event)
        finally:
            await plugin.terminate()
        self.assertIs(Platform.commit_event, original)
        await adapter.handle_msg(message("10001", MessageType.FRIEND_MESSAGE))
        self.assertEqual(adapter._event_queue.qsize(), 1)


if __name__ == "__main__":
    unittest.main()
