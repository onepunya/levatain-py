import time

from src.core.plugin import plugin
from src.wa.jid import jid_to_string
from src.wa.messages import msg


async def run(sock, ctx):
    try:
        from neonize.proto.Neonize_pb2 import MutationInfo, PatchInfo
        from neonize.proto.waSyncAction.WAWebProtobufSyncAction_pb2 import (
            ClearChatAction,
            SyncActionValue,
        )

        now = time.time_ns()
        mutation = MutationInfo(
            Index=["clearChat", jid_to_string(ctx.chat), "1", "0"],
            Version=6,
            Value=SyncActionValue(
                timestamp=now // 1_000_000, clearChatAction=ClearChatAction()
            ),
        )
        await sock.client.send_app_state(
            PatchInfo(Timestamp=now, Type=PatchInfo.REGULAR_HIGH, Mutations=[mutation])
        )
        await ctx.reply("🧹 Group chat history cleared (bot side).")
    except Exception as exc:
        await ctx.reply(msg("fail.clearchat", {"msg": exc}))


PLUGIN = (
    plugin("clearchat", "cleargc")
    .in_("group")
    .desc("Clear group chat history (admin view)")
    .prefix_only()
    .admin_only()
    .group_only()
    .signal(
        "User asks to clear/delete group chat history",
        ["clearchat", "bersihkan chat group ini"],
    )
    .run(run)
)
