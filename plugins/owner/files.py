from pathlib import Path

from src.core.plugin import plugin

HIDDEN = {".env", "session", ".git", ".venv"}
MAX_READ = 200_000


def _resolve(ctx, raw: str) -> Path:
    base = ctx.settings.base_dir.resolve()
    target = (base / (raw or ".")).resolve()
    if target != base and base not in target.parents:
        raise ValueError("Path keluar dari folder project.")
    return target


async def run(sock, ctx):
    args = ctx.raw_args
    command = ctx.command
    try:
        if command in ("writefile",):
            if "\n" not in args:
                await ctx.reply("❌ Format: `.writefile path/file.txt\\nisi konten`")
                return
            rel, content = args.split("\n", 1)
            target = _resolve(ctx, rel.strip())
            if target.name in HIDDEN:
                raise ValueError("File terlarang.")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            await ctx.reply(f"✅ Ditulis: `{rel.strip()}` ({len(content)} karakter)")
            return
        if command == "readfile":
            target = _resolve(ctx, args.strip())
            if target.name in HIDDEN:
                raise ValueError("File terlarang.")
            if not target.is_file():
                await ctx.reply(f"❌ File tidak ditemukan: `{args.strip()}`")
                return
            text = target.read_text(encoding="utf-8", errors="replace")
            if len(text) > MAX_READ:
                text = text[:MAX_READ] + "\n… (dipotong)"
            await ctx.reply(f"📄 `{args.strip()}`\n```\n{text}\n```")
            return
        if command in ("deletefile", "rmfile"):
            target = _resolve(ctx, args.strip())
            if target.name in HIDDEN or target == ctx.settings.base_dir.resolve():
                raise ValueError("File terlarang.")
            if target.is_dir():
                raise ValueError("Itu folder, bukan file.")
            if not target.exists():
                await ctx.reply(f"❌ File tidak ditemukan: `{args.strip()}`")
                return
            target.unlink()
            await ctx.reply(f"🗑️ Dihapus: `{args.strip()}`")
            return
        target = _resolve(ctx, args.strip() or ".")
        if not target.is_dir():
            await ctx.reply(f"❌ Folder tidak ditemukan: `{args.strip()}`")
            return
        entries = []
        for item in sorted(
            target.iterdir(), key=lambda p: (p.is_file(), p.name.lower())
        ):
            if item.name in {
                "__pycache__",
                ".venv",
                ".git",
                "session",
            } or item.name.endswith(".pyc"):
                continue
            entries.append(f"{'📁' if item.is_dir() else '📄'} {item.name}")
        base = ctx.settings.base_dir.resolve()
        rel = target.relative_to(base)
        await ctx.reply(f"📂 `{rel}`\n\n" + ("\n".join(entries[:200]) or "(kosong)"))
    except Exception as exc:
        await ctx.reply(f"❌ {exc}")


PLUGIN = (
    plugin("writefile", "readfile", "deletefile", "listdir", "rmfile", "lsdir")
    .in_("owner")
    .desc("Read, write, delete, or list files inside the bot workspace. Owner only.")
    .show_all_aliases()
    .owner_only()
    .signal(
        "Owner asks to create, write, read, delete, or list files/folders in the bot project workspace",
        [
            "writefile notes.txt\nisi catatan",
            "readfile package.json",
            "deletefile temp.txt",
            "listdir plugins/owner",
        ],
    )
    .run(run)
)
