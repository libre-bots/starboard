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

starboard-cmd =
    .name = starboard
    .description = Richte das Starboard dieses Servers ein
starboard-cmd-setup =
    .name = setup
    .description = Wähle den Board-Kanal, das Emoji und wie viele Reaktionen eine Nachricht braucht
starboard-cmd-setup-channel =
    .name = kanal
    .description = Der Kanal, in den die Nachrichten mit Sternen kommen
starboard-cmd-setup-emoji =
    .name = emoji
    .description = Das Emoji, das zählt, ⭐ wenn du es weglässt
starboard-cmd-setup-required =
    .name = anzahl
    .description = Wie viele Reaktionen eine Nachricht braucht, 3 wenn du es weglässt
starboard-cmd-reset =
    .name = reset
    .description = Schalte das Starboard aus und lösche seine Einstellungen

starboard-setup-done = Eine Nachricht kommt nach { $channel }, sobald sie { $required } { $emoji } hat.
    .title = Starboard eingerichtet
starboard-setup-emoji = { $emoji } kann ich nicht zählen. Wähle ein normales Emoji oder ein eigenes Emoji dieses Servers.
    .title = Kein Emoji, das ich zählen kann
starboard-setup-permissions = In { $channel } fehlen mir noch diese Rechte: { $permissions }.
    .title = Fehlende Rechte

starboard-permission-view-channel = Kanäle ansehen
starboard-permission-send-messages = Nachrichten senden
starboard-permission-read-message-history = Nachrichtenverlauf anzeigen
starboard-permission-add-reactions = Reaktionen hinzufügen
starboard-permission-attach-files = Dateien anhängen

starboard-reset = Damit schaltest du das Starboard aus und löschst seine Einstellungen: den Board-Kanal, das Emoji und wie viele Reaktionen eine Nachricht braucht.
    .title = Starboard zurücksetzen?
    .warning = Das lässt sich nicht rückgängig machen. Posts, die schon auf dem Board sind, bleiben.
    .confirm = Starboard zurücksetzen
    .cancel = Abbrechen
    .modal = Starboard zurücksetzen
    .input = Gib zur Bestätigung den Servernamen ein
    .mismatch = Der Name passt nicht zu diesem Server, deshalb bleibt das Starboard, wie es ist.
starboard-reset-none = Dieser Server hat kein Starboard, das sich zurücksetzen ließe.
    .title = Nichts zurückzusetzen
starboard-reset-not-reset =
    .title = Nichts zurückgesetzt
starboard-reset-done = Das Starboard ist aus und seine Einstellungen sind gelöscht. Mit { $setup } richtest du es wieder ein.
    .title = Starboard zurückgesetzt
starboard-reset-unconfirmed = Ich konnte meine Daten nicht erreichen, um das abzuschließen, und weiß deshalb nicht, ob zurückgesetzt wurde. Prüfe es in einer Minute mit { $reset }.
    .title = Zurücksetzen nicht bestätigt
starboard-reset-kept = Nichts wurde geändert.
    .title = Starboard bleibt

starboard-error-emoji = Dieses Emoji kann ich für das Board nicht verwenden. Wähle ein anderes.
    .title = Emoji nicht angenommen
starboard-error-threshold = Die Anzahl der Reaktionen muss zwischen 1 und 1000 liegen.
    .title = Anzahl nicht angenommen
