bot-description = Stellt die Nachrichten, die deinen Mitgliedern am besten gefallen, auf ein eigenes Board.

privacy-category-starboard-settings = { $count ->
    [one] die Starboard-Einstellungen des Servers
   *[other] { $count } Sätze Starboard-Einstellungen
}
privacy-category-starboard-emojis = { $count ->
    [one] { $count } Starboard-Emoji
   *[other] { $count } Starboard-Emojis
}
privacy-category-starboard-tiers = { $count ->
    [one] { $count } Anzeigestufe
   *[other] { $count } Anzeigestufen
}
privacy-category-starboard-entries = { $count ->
    [one] { $count } Nachricht auf einem Starboard
   *[other] { $count } Nachrichten auf einem Starboard
}
privacy-category-starboard-message-flags = { $count ->
    [one] { $count } Entscheidung von Moderatoren zu einer Nachricht
   *[other] { $count } Entscheidungen von Moderatoren zu Nachrichten
}
privacy-category-starboard-post-deletions = { $count ->
    [one] { $count } Starboard-Post, den der Bot noch löschen muss
   *[other] { $count } Starboard-Posts, die der Bot noch löschen muss
}

starboard-cmd-settings =
    .name = einstellungen
    .description = Stelle ein, wie das Starboard auf diesem Server arbeitet
starboard-cmd-overview =
    .name = übersicht
    .description = Öffne das Einstellungs-Panel mit allen Einstellungen auf einen Blick
starboard-cmd-board =
    .name = board
    .description = Zeige oder ändere den Board-Kanal und schalte das Board an oder aus
starboard-cmd-board-channel =
    .name = kanal
    .description = Der Kanal, in den die Nachrichten mit Sternen kommen
starboard-cmd-board-active =
    .name = aktiv
    .description = Ob Nachrichten auf das Board kommen
starboard-cmd-counting =
    .name = zählen
    .description = Zeige oder ändere, wie viele Reaktionen eine Nachricht braucht und welche zählen
starboard-cmd-counting-required =
    .name = anzahl
    .description = Wie viele Reaktionen eine Nachricht aufs Board bringen
starboard-cmd-counting-remove-at =
    .name = entfernen-ab
    .description = Bei wie vielen Reaktionen ein Post das Board wieder verlässt
starboard-cmd-counting-own-reactions =
    .name = eigene-reaktionen
    .description = Ob die eigenen Reaktionen des Autors zählen
starboard-cmd-counting-bot-messages =
    .name = bot-nachrichten
    .description = Ob Nachrichten von Bots aufs Board kommen können
starboard-cmd-emojis =
    .name = emojis
    .description = Zeige oder ändere die Emojis, die für oder gegen eine Nachricht zählen
starboard-cmd-emojis-plus =
    .name = plus
    .description = Emojis, die für eine Nachricht zählen, eins nach dem anderen
starboard-cmd-emojis-minus =
    .name = minus
    .description = Emojis, die gegen eine Nachricht zählen, eins nach dem anderen, oder - für keine
starboard-cmd-reset =
    .name = zurücksetzen
    .description = Schalte das Starboard aus und lösche seine Einstellungen

starboard-permission-view-channel = Kanäle ansehen
starboard-permission-send-messages = Nachrichten senden
starboard-permission-read-message-history = Nachrichtenverlauf anzeigen
starboard-permission-add-reactions = Reaktionen hinzufügen
starboard-permission-attach-files = Dateien anhängen

starboard-board =
    .title = Board
    .channel = Kanal: { $channel }
    .channel-none = Kanal: keiner
    .active = Aktiv: ja
    .inactive = Aktiv: nein
    .missing = Mir fehlen diese Rechte in { $channel }: { $permissions }
starboard-board-no-channel = Das Board braucht einen Kanal, bevor es angehen kann. Wähle einen mit der Option kanal.
    .title = Kein Board-Kanal
    .panel = Das Board braucht einen Kanal, bevor es angehen kann. Wähle zuerst einen im Kanal-Menü.
starboard-board-permissions = In { $channel } fehlen mir noch diese Rechte: { $permissions }.
    .title = Fehlende Rechte

starboard-counting =
    .title = Zählen
    .required = Nötige Reaktionen: { $count }
    .remove-at = Post entfernt bei: { $count }
    .remove-at-default = Post entfernt bei: { $count } (eins unter den nötigen Reaktionen)
    .own-reactions = Eigene Reaktionen zählen: ja
    .no-own-reactions = Eigene Reaktionen zählen: nein
    .bot-messages = Bot-Nachrichten auf dem Board: ja
    .no-bot-messages = Bot-Nachrichten auf dem Board: nein
starboard-counting-remove-at = „Post entfernt bei“ ist { $remove_at }, muss aber unter den nötigen Reaktionen ({ $required }) liegen. Senke entfernen-ab oder erhöhe anzahl.
    .title = Zahlen passen nicht zusammen
starboard-counting-not-a-number = { $value } kann ich nicht als Zahl lesen. Gib eine ganze Zahl ein, zum Beispiel 3.
    .title = Keine Zahl

starboard-emojis =
    .title = Emojis
    .plus = Plus: { $emojis }
    .minus = Minus: { $emojis }
    .none = keine
    .count = { $count } von 10 Emojis
starboard-emojis-not-an-emoji = { $piece } kann ich nicht zählen. Nimm normale Emojis oder eigene Emojis dieses Servers.
    .title = Kein Emoji, das ich zählen kann
starboard-emojis-plus-empty = Mindestens ein Emoji muss für eine Nachricht zählen, deshalb braucht plus eins oder mehr.
    .title = Plus darf nicht leer sein
starboard-emojis-twice = { $emoji } kommt zweimal vor. Gib jedes Emoji nur einmal an, bei plus oder bei minus.
    .title = Emoji doppelt
starboard-emojis-too-many = Das sind { $count } Emojis, das Board nimmt aber höchstens 10, plus und minus zusammen. Wähle weniger.
    .title = Zu viele Emojis

starboard-language =
    .title = Sprache
    .current = Sprache: { $language }
    .use = Ich nutze sie für Nachrichten, die alle auf dem Server sehen.

starboard-overview =
    .title = Starboard-Einstellungen
    .board-on = Board: { $channel }, an
    .board-off = Board: { $channel }, aus
    .no-channel = kein Kanal
    .counting = Zählen: { $required } nötig, entfernt bei { $remove_at }
    .emojis = Emojis: plus { $plus }, minus { $minus }
    .choose = Einstellung wählen

starboard-panel =
    .back = Zurück zur Übersicht
    .channel = Board-Kanal wählen
    .switch-on = Einschalten
    .switch-off = Ausschalten
    .numbers = Zahlen ändern
    .count-own = Eigene Reaktionen zählen
    .ignore-own = Eigene Reaktionen ignorieren
    .allow-bots = Bot-Nachrichten zulassen
    .ignore-bots = Bot-Nachrichten ignorieren
    .emojis = Emojis ändern
    .language = Sprache wählen

starboard-counting-modal =
    .title = Zahlen ändern
    .required = Nötige Reaktionen
    .required-hint = 1 bis 1000
    .remove-at = Post entfernt bei
    .remove-at-hint = Leer: eins unter den nötigen Reaktionen
starboard-emojis-modal =
    .title = Emojis ändern
    .plus = Plus (zählen für eine Nachricht)
    .plus-hint = Zum Beispiel ⭐ 👍
    .minus = Minus (zählen gegen eine Nachricht)
    .minus-hint = Leer oder - für keine

starboard-reset = Damit schaltest du das Starboard aus und löschst seine Einstellungen: den Board-Kanal, die Emojis und wie viele Reaktionen eine Nachricht braucht.
    .title = Starboard zurücksetzen?
    .warning = Das lässt sich nicht rückgängig machen. Posts, die schon auf dem Board sind, bleiben.
    .confirm = Starboard zurücksetzen
    .cancel = Abbrechen
    .modal = Starboard zurücksetzen
    .input = Gib zur Bestätigung den Servernamen ein
    .mismatch = Der Name passt nicht zu diesem Server, deshalb bleibt das Starboard, wie es ist.
starboard-reset-not-reset =
    .title = Nichts zurückgesetzt
starboard-reset-done = Das Starboard ist aus und seine Einstellungen sind gelöscht. Mit { $board } richtest du es wieder ein.
    .title = Starboard zurückgesetzt
starboard-reset-unconfirmed = Ich konnte meine Daten nicht erreichen, um das abzuschließen, und weiß deshalb nicht, ob zurückgesetzt wurde. Prüfe es in einer Minute mit { $reset }.
    .title = Zurücksetzen nicht bestätigt
starboard-reset-kept = Nichts wurde geändert.
    .title = Starboard bleibt

starboard-error-emoji = Dieses Emoji kann ich für das Board nicht verwenden. Wähle ein anderes.
    .title = Emoji nicht angenommen
starboard-error-threshold = Die Anzahl der Reaktionen muss zwischen 1 und 1000 liegen.
    .title = Anzahl nicht angenommen
starboard-error-setting = Einen dieser Werte nimmt das Starboard nicht an. Ändere ihn und versuch es noch einmal.
    .title = Einstellung nicht angenommen
starboard-error-limit = Das ist mehr, als das Starboard fasst: höchstens 10 Emojis insgesamt. Wähle weniger.
    .title = Zu viele
