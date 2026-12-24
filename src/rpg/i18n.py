T = {
    'not_registered': ('❌ You must register first.\nType *.register <username> <age> <province>*', '❌ Kamu harus registrasi dulu.\nKetik *.register <username> <umur> <provinsi>*'),
    'already_started': ('❌ You already have a character.\nUse *.profile* to view it.', '❌ Kamu sudah punya karakter.\nPakai *.profile* untuk melihatnya.'),
    'invalid_lang': ('❌ Language must be *en* or *id*.', '❌ Bahasa harus *en* atau *id*.'),
    'start_success': ('🎉 *Character Created!*\n\n👤 Name: *{0}*\n⚔️ Class: *{1}*\n📊 Level: *1*\n💰 Starting gold: *{2}*\n\nType *.profile* to see your status.\nType *.daily* to claim daily Aether.\nType *.hunt* to fight monsters.', '🎉 *Karakter Berhasil Dibuat!*\n\n👤 Nama: *{0}*\n⚔️ Class: *{1}*\n📊 Level: *1*\n💰 Modal awal: *{2}*\n\nKetik *.profile* untuk lihat status.\nKetik *.daily* untuk klaim Aether harian.\nKetik *.hunt* untuk lawan monster.'),
    'no_character': ("❌ You don't have a character yet.\nType *.start <class> <lang>* to begin.\nExample: *.start swordman id*", '❌ Kamu belum punya karakter.\nKetik *.start <class> <lang>* untuk mulai.\nContoh: *.start swordman id*'),
    'lang_changed': ('✅ RPG language set to *English*.', '✅ Bahasa RPG diganti ke *Indonesia*.'),
    'profile_title': ('📜 Character Profile', '📜 Profil Karakter'),
    'inv_title': ('🎒 Inventory', '🎒 Inventory'),
    'inv_slots': ('Slots: {0}/{1}', 'Slot: {0}/{1}'),
    'shop_title': ('🏪 Aether Shop', '🏪 Toko Aether'),
    'shop_footer': ('*.buy <id> [qty]*  ·  *.sell <id> [qty]*', '*.buy <id> [qty]*  ·  *.sell <id> [qty]*'),
    'buy_need': ('❌ Usage: *.buy <item_id> [qty]*\nExample: *.buy wooden_sword 1*', '❌ Cara: *.buy <item_id> [qty]*\nContoh: *.buy wooden_sword 1*'),
    'item_not_found': ('❌ Item not in inventory.', '❌ Item tidak ada di inventory.'),
    'not_for_sale': ('❌ That item is not sold in the shop.', '❌ Item itu tidak dijual di toko.'),
    'no_money': ('❌ Not enough Aether.\nNeed *{0}* · Have *{1}*', '❌ Aether tidak cukup.\nButuh *{0}* · Punya *{1}*'),
    'inv_full': ('❌ Inventory is full.', '❌ Inventory penuh.'),
    'buy_ok': ('✅ Bought *{0}* x{1}\n💰 -{2}\n🏦 Balance: *{3}*', '✅ Membeli *{0}* x{1}\n💰 -{2}\n🏦 Saldo: *{3}*'),
    'sell_need': ('❌ Usage: *.sell <item_id> [qty]*\nExample: *.sell wooden_sword*', '❌ Cara: *.sell <item_id> [qty]*\nContoh: *.sell wooden_sword*'),
    'sell_ok': ('✅ Sold *{0}* x{1}\n💰 +{2}\n🏦 Balance: *{3}*', '✅ Menjual *{0}* x{1}\n💰 +{2}\n🏦 Saldo: *{3}*'),
    'equip_need_id': ('❌ Specify item id.\nExample: *.equip wooden_sword*', '❌ Sebutkan id item.\nContoh: *.equip wooden_sword*'),
    'not_equipment': ('❌ That item cannot be equipped.', '❌ Item itu tidak bisa dipakai.'),
    'level_too_low': ('❌ Requires level *{0}*.', '❌ Butuh level *{0}*.'),
    'equip_ok': ('✅ Equipped *{0}* ({1})', '✅ Memakai *{0}* ({1})'),
    'unequip_need_slot': ('❌ Specify slot: *weapon*, *armor*, or *accessory*\nExample: *.unequip weapon*', '❌ Sebutkan slot: *weapon*, *armor*, atau *accessory*\nContoh: *.unequip weapon*'),
    'slot_empty': ('❌ That slot is empty.', '❌ Slot itu kosong.'),
    'unequip_ok': ('✅ Unequipped *{0}* from {1}', '✅ Melepas *{0}* dari {1}'),
    'daily_already': ('⏳ You already claimed today.\nCome back in *{0}*.', '⏳ Kamu sudah klaim hari ini.\nKembali lagi dalam *{0}*.'),
    'daily_claimed': ('✅ Daily reward claimed!\n\n💰 +{0}\n🏦 Balance: *{1}*', '✅ Hadiah harian diklaim!\n\n💰 +{0}\n🏦 Saldo: *{1}*'),
    'hunt_busy': ('⏳ You are already hunting. Please wait.', '⏳ Kamu sedang berburu. Tunggu dulu.'),
    'hunt_cooldown': ('⏳ Hunt cooldown.\nWait *{0}* before hunting again.', '⏳ Cooldown berburu.\nTunggu *{0}* sebelum hunt lagi.'),
    'hunt_search': ('🔍 Searching for monsters...', '🔍 Mencari monster...'),
    'hunt_too_weak': ('❌ Too weak for *{0}*.\nRequired level: *{1}*+', '❌ Terlalu lemah untuk *{0}*.\nLevel minimal: *{1}*+'),
    'hunt_found': ('{0} Found *{1}*!\nHP: {2}\n⚔️ Engaging...', '{0} Menemukan *{1}*!\nHP: {2}\n⚔️ Bertarung...'),
    'hunt_fighting': ('⚔️ Turn {0}\n❤️ You: {1}\n👾 Enemy: {2}', '⚔️ Giliran {0}\n❤️ Kamu: {1}\n👾 Musuh: {2}'),
    'hunt_win': ('🏆 *Victory!*\n\n{0} Defeated *{1}*\n✨ EXP +{2}\n💰 +{3}\n🔄 Turns: {4}', '🏆 *Menang!*\n\n{0} Mengalahkan *{1}*\n✨ EXP +{2}\n💰 +{3}\n🔄 Giliran: {4}'),
    'hunt_flee': ('🏃 *Stalemate*\n\n{0} Could not finish *{1}*\n✨ EXP +{2}', '🏃 *Seri*\n\n{0} Tidak berhasil kalahkan *{1}*\n✨ EXP +{2}'),
    'hunt_lose': ('💀 *Defeated...*\n\n{0} Lost to *{1}*\n✨ Consolation EXP +{2}\nRest and try again.', '💀 *Kalah...*\n\n{0} Kalah dari *{1}*\n✨ EXP penghibur +{2}\nIstirahat dulu, coba lagi.'),
    'drop_line': ('🎁 Drop: {0}', '🎁 Drop: {0}'),
    'level_up_caption': ('🎉 Level Up! {0} → {1}', '🎉 Naik Level! {0} → {1}'),
    'bank_title': ('🏦 Bank', '🏦 Bank'),
    'bank_status': ('👛 Wallet: *{0}*\n🏦 Bank: *{1}*', '👛 Dompet: *{0}*\n🏦 Bank: *{1}*'),
    'bank_help': ('*.bank* — status\n*.bank deposit <amt|all>*\n*.bank withdraw <amt|all>*', '*.bank* — status\n*.bank deposit <jml|all>*\n*.bank withdraw <jml|all>*'),
    'bank_min': ('❌ Minimum *{0}*', '❌ Minimal *{0}*'),
    'bank_full': ('❌ Bank full (max *{0}*)', '❌ Bank penuh (maks *{0}*)'),
    'bank_no': ('❌ Not enough in bank (*{0}*)', '❌ Saldo bank tidak cukup (*{0}*)'),
    'bank_deposit_ok': ('✅ Deposited *{0}*\n👛 Wallet: *{1}*\n🏦 Bank: *{2}*', '✅ Menabung *{0}*\n👛 Dompet: *{1}*\n🏦 Bank: *{2}*'),
    'bank_withdraw_ok': ('✅ Withdrew *{0}*\n👛 Wallet: *{1}*\n🏦 Bank: *{2}*', '✅ Menarik *{0}*\n👛 Dompet: *{1}*\n🏦 Bank: *{2}*'),
    'pay_need': ('❌ Tag/reply someone and specify amount.\nExample: *.pay @user 100* or reply + *.pay 100*', '❌ Tag/reply seseorang dan sebutkan jumlah.\nContoh: *.pay @user 100* atau reply + *.pay 100*'),
    'give_need': ('❌ Tag/reply + item id.\nExample: *.give @user wooden_sword* or reply + *.give wooden_sword*', '❌ Tag/reply + id item.\nContoh: *.give @user wooden_sword* atau reply + *.give wooden_sword*'),
    'no_target': ('❌ Target not found. Tag, reply, or use their number.', '❌ Target tidak ditemukan. Tag, reply, atau pakai nomornya.'),
    'self_trade': ('❌ You cannot trade with yourself.', '❌ Tidak bisa trade ke diri sendiri.'),
    'target_no_rpg': ('❌ Target has no RPG character.', '❌ Target belum punya karakter RPG.'),
    'bad_amount': ('❌ Invalid amount.', '❌ Jumlah tidak valid.'),
    'pay_ok': ('✅ Sent *{0}* to *{1}*', '✅ Mengirim *{0}* ke *{1}*'),
    'target_full': ('❌ Target inventory is full.', '❌ Inventory target penuh.'),
    'give_ok': ('✅ Gave *{0}* x{1} to *{2}*', '✅ Memberi *{0}* x{1} ke *{2}*'),
    'gamble_help': ('*.judi coin <bet> <head|tail>*\nMin 10Æ · Max 500Æ · Win ×1.9\nCooldown only — bank is safe', '*.judi coin <taruhan> <angka|gambar>*\nMin 10Æ · Maks 500Æ · Menang ×1.9\nHanya dari dompet — bank aman'),
    'gamble_cd': ('⏳ Gamble cooldown *{0}*', '⏳ Cooldown judi *{0}*'),
    'gamble_max': ('❌ Max bet *{0}*', '❌ Taruhan maks *{0}*'),
    'gamble_bad_pick': ('❌ Pick *head* or *tail* (angka/gambar)', '❌ Pilih *angka* atau *gambar* (head/tail)'),
    'gamble_win': ('🪙 *You win!*\nPick: {0} · Result: {1}\n💰 +{2}\n👛 Wallet: *{3}*', '🪙 *Menang!*\nPilih: {0} · Hasil: {1}\n💰 +{2}\n👛 Dompet: *{3}*'),
    'gamble_lose': ('🪙 *You lose*\nPick: {0} · Result: {1}\n💰 -{2}\n👛 Wallet: *{3}*', '🪙 *Kalah*\nPilih: {0} · Hasil: {1}\n💰 -{2}\n👛 Dompet: *{3}*'),
    'quest_title': ('📋 Daily Quests', '📋 Quest Harian'),
    'quest_need': ('Usage: *.quest* or *.quest claim <id>*\nIds: hunt_3, hunt_10, earn_200, earn_500', 'Cara: *.quest* atau *.quest claim <id>*\nId: hunt_3, hunt_10, earn_200, earn_500'),
    'quest_claimed': ('❌ Already claimed today.', '❌ Sudah diklaim hari ini.'),
    'quest_incomplete': ('❌ Not finished yet ({0}/{1})', '❌ Belum selesai ({0}/{1})'),
    'quest_claim_ok': ('✅ Quest *{0}* claimed!\n✨ +{1} EXP · 💰 +{2}', '✅ Quest *{0}* diklaim!\n✨ +{1} EXP · 💰 +{2}'),
    'party_in': ('❌ You are already in a party.', '❌ Kamu sudah dalam party.'),
    'party_no': ('❌ You are not in a party.', '❌ Kamu tidak dalam party.'),
    'party_created': ('✅ Party created! Invite with *.party invite @user*', '✅ Party dibuat! Undang dengan *.party invite @user*'),
    'party_not_leader': ('❌ Only the leader can invite.', '❌ Hanya leader yang bisa undang.'),
    'party_full': ('❌ Party is full (max 4).', '❌ Party penuh (maks 4).'),
    'party_invited': ('✅ Invited *{0}* to the party.', '✅ Mengundang *{0}* ke party.'),
    'party_no_invite': ('❌ No pending party invite.', '❌ Tidak ada undangan party.'),
    'party_accepted': ('✅ Joined the party!', '✅ Bergabung ke party!'),
    'party_left': ('✅ Left the party.', '✅ Keluar dari party.'),
    'guild_need_name': ('❌ Usage: *.guild create <name>* or *.guild join <name>*', '❌ Cara: *.guild create <nama>* atau *.guild join <nama>*'),
    'guild_in': ('❌ You are already in a guild.', '❌ Kamu sudah dalam guild.'),
    'guild_bad_name': ('❌ Guild name 3–20 chars (letters, numbers, space, - _).', '❌ Nama guild 3–20 karakter (huruf, angka, spasi, - _).'),
    'guild_taken': ('❌ That guild name is taken.', '❌ Nama guild sudah dipakai.'),
    'guild_created': ('✅ Guild *{0}* created! (-{1})', '✅ Guild *{0}* dibuat! (-{1})'),
    'guild_not_found': ('❌ Guild not found.', '❌ Guild tidak ditemukan.'),
    'guild_full': ('❌ Guild is full.', '❌ Guild penuh.'),
    'guild_joined': ('✅ Joined guild *{0}*!', '✅ Bergabung ke guild *{0}*!'),
    'guild_no': ('❌ You are not in a guild.', '❌ Kamu tidak dalam guild.'),
    'guild_left': ('✅ Left the guild.', '✅ Keluar dari guild.'),
    'invalid_class': ('❌ Invalid class.\nAvailable: *swordman*, *mage*, *archer*, *guardian*', '❌ Class tidak valid.\nTersedia: *swordman*, *mage*, *archer*, *guardian*'),
    'balance': ('💰 Your Aether: *{0}*', '💰 Aether kamu: *{0}*'),
}


def pick_lang(value):
    text = str(value or "").lower().strip()
    if text in ("en", "english", "eng"):
        return "en"
    if text in ("id", "indonesia", "ind", "indonesian"):
        return "id"
    return None


def t(key: str, lang: str = "en", *args) -> str:
    pair = T.get(key)
    if not pair:
        return key
    template = pair[0] if lang == "en" else pair[1]
    if args:
        try:
            return template.format(*args)
        except (IndexError, KeyError, ValueError):
            return template
    return template
