bot-description = Stellt die Nachrichten, die deinen Mitgliedern am besten gefallen, auf ein eigenes Board.

bot-presence-posts = { $posts ->
    [one] { $posts } Nachricht mit Sternen ⭐
   *[other] { $posts } Nachrichten mit Sternen ⭐
}
bot-presence-stars-align = die Sterne stehen günstig 🌟
bot-presence-stars = mit { $stars ->
    [one] { $stars } Stern ✨
   *[other] { $stars } Sternen ✨
}
bot-presence-hall-of-fame = um die Ruhmeshalle 💫
bot-presence-boards = über { $boards ->
    [one] { $boards } Starboard ⭐
   *[other] { $boards } Starboards ⭐
}
bot-presence-shooting-stars = nach Sternschnuppen 🌟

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
starboard-cmd-behaviour =
    .name = verhalten
    .description = Zeige oder ändere, wie Posts ihren Nachrichten folgen und womit ich auf sie reagiere
starboard-cmd-post =
    .name = post
    .description = Zeige oder ändere, wie Posts aussehen: Kopie oder Weiterleitung, Name, Link, Vorschauen, Grenzen
starboard-cmd-tiers =
    .name = stufen
    .description = Zeige oder ändere Stufen, die Posts nach ihrer Zahl ein eigenes Emoji und eine eigene Farbe geben
starboard-cmd-reset =
    .name = zurücksetzen
    .description = Schalte das Starboard aus und lösche seine Einstellungen

starboard-permission-view-channel = Kanäle ansehen
starboard-permission-send-messages = Nachrichten senden
starboard-permission-read-message-history = Nachrichtenverlauf anzeigen
starboard-permission-add-reactions = Reaktionen hinzufügen
starboard-permission-attach-files = Dateien anhängen

starboard-state =
    .on = An
    .off = Aus

starboard-board =
    .title = Board
    .subtitle = Wohin die Nachrichten mit Sternen kommen und ob das Board an ist.
    .channel = Kanal
    .no-channel = Noch kein Kanal
    .choose = Wähle einen im Menü darunter.
    .status = Status
    .missing = Mir fehlen Rechte in { $channel }
starboard-board-no-channel = Das Board braucht einen Kanal, bevor es angehen kann.
    .title = Kein Board-Kanal
    .hint = Wähle einen mit der Option kanal.
    .panel-hint = Wähle zuerst einen im Kanal-Menü.
starboard-board-permissions = In { $channel } fehlen mir noch diese Rechte: { $permissions }.
    .title = Fehlende Rechte
    .hint = Gib sie mir in den Kanaleinstellungen oder wähle einen anderen Kanal.

starboard-counting =
    .title = Zählen
    .subtitle = Wie viele Reaktionen eine Nachricht aufs Board bringen und welche zählen.
    .required = Nötige Reaktionen
    .remove-at = Post entfernt bei
    .remove-at-default = Eins unter den nötigen Reaktionen, solange du nichts anderes festlegst.
    .own-reactions = Eigene Reaktionen zählen
    .bot-messages = Bot-Nachrichten zulassen
starboard-counting-remove-at = „Post entfernt bei“ ist { $remove_at }, muss aber unter den nötigen Reaktionen ({ $required }) liegen.
    .title = Zahlen passen nicht zusammen
    .hint = Senke den Wert oder erhöhe die nötigen Reaktionen.
starboard-counting-not-a-number = { $value } kann ich nicht als Zahl lesen.
    .title = Keine Zahl
    .hint = Gib eine ganze Zahl ein, zum Beispiel 3.

starboard-emojis =
    .title = Emojis
    .subtitle = Die Reaktionen, die für oder gegen eine Nachricht zählen.
    .plus = Plus
    .plus-hint = Zählen für eine Nachricht
    .minus = Minus
    .minus-hint = Zählen gegen eine Nachricht
    .none = keine
    .count = { $count } von 10 Emojis, plus und minus zusammen
    .deleted = { $id } (gelöscht)
starboard-emojis-not-an-emoji = { $piece } kann ich nicht zählen.
    .title = Kein Emoji, das ich zählen kann
    .hint = Nimm normale Emojis oder eigene Emojis dieses Servers.
starboard-emojis-plus-empty = Mindestens ein Emoji muss für eine Nachricht zählen.
    .title = Plus darf nicht leer sein
    .hint = Gib bei plus mindestens ein Emoji an.
starboard-emojis-twice = { $emoji } kommt zweimal vor.
    .title = Emoji doppelt
    .hint = Gib jedes Emoji nur einmal an, bei plus oder bei minus.
starboard-emojis-too-many = Das sind { $count } Emojis, das Board nimmt aber höchstens 10, plus und minus zusammen.
    .title = Zu viele Emojis
    .hint = Wähle weniger.

starboard-behaviour =
    .title = Verhalten
    .subtitle = Wie Posts ihren Nachrichten folgen und wie ich auf sie reagiere.
starboard-sync-edits = Bearbeitungen übernehmen
    .hint = Bearbeitet jemand eine Nachricht mit Sternen, passe ich ihre Kopie an.
starboard-sync-deletes = Löschungen übernehmen
    .hint = Löscht jemand eine Nachricht mit Sternen, lösche ich auch ihren Post.
starboard-on-post-deleted = Wenn ein Post gelöscht wird
    .hint = Was geschieht, wenn jemand einen Post auf dem Board von Hand löscht.
    .nothing = Nichts
    .nothing-hint = Löscht jemand einen Post, kann die nächste Reaktion die Nachricht wieder posten.
    .repost = Neu posten
    .repost-hint = Löscht jemand einen Post, poste ich die Nachricht sofort wieder.
    .freeze = Einfrieren
    .freeze-hint = Löscht jemand einen Post, zählt die Nachricht nicht mehr und bleibt vom Board fern.
    .trash = Papierkorb
    .trash-hint = Löscht jemand einen Post, zählt die Nachricht nicht mehr und gilt als von Moderatoren entfernt.
starboard-react-on-post = Meine Reaktionen auf Posts
    .hint = Womit ich auf einen Post reagiere, wenn ich eine Nachricht poste.
    .none = Keine
    .none-hint = Poste ich eine Nachricht, reagiere ich nicht auf den Post.
    .upvote = Plus
    .upvote-hint = Poste ich eine Nachricht, reagiere ich auf den Post mit dem ersten Plus-Emoji.
    .upvote-downvote = Plus und Minus
    .upvote-downvote-hint = Poste ich eine Nachricht, reagiere ich auf den Post mit dem ersten Plus- und ersten Minus-Emoji.

starboard-post-style = Art der Posts
    .hint = Wie ich eine Nachricht auf das Board bringe: als Kopie, die ich baue, oder als Discord-Weiterleitung.
    .copy = Kopie
    .copy-hint = Ich baue den Post aus der Nachricht: Autor, Text, Vorschauen und Bilder.
    .forward = Weiterleitung
    .forward-hint = Eine Discord-Weiterleitung der Nachricht, wie sie jetzt ist, darüber meine Zählnachricht.
starboard-name-style = Name des Autors
    .hint = Welchen der Namen des Autors der Post zeigt.
    .nickname = Spitzname
    .nickname-hint = Posts zeigen den Spitznamen des Autors auf diesem Server, sonst seinen Anzeigenamen.
    .display-name = Anzeigename
    .display-name-hint = Posts zeigen den Namen, den der Autor auf jedem Server hat.
    .username = Benutzername
    .username-hint = Posts zeigen den eindeutigen Benutzernamen des Autors.
starboard-mention-author = Autor erwähnen
    .hint = Der Post erwähnt den Autor ohne Ping, statt ihn beim Namen zu nennen.
starboard-show-avatar = Avatar
    .hint = Der Post zeigt den Avatar des Autors neben seinem Namen.
starboard-show-reply = Beantwortete Nachricht
    .hint = Der Post einer Antwort zeigt einen Ausschnitt der beantworteten Nachricht.
starboard-jump-link = Link zur Nachricht
    .hint = Wie der Post auf die Nachricht verlinkt, die er zeigt.
    .button = Button
    .button-hint = Ein Button „Zur Nachricht springen“ unten im Post.
    .link = Link
    .link-hint = Ein Link „Zur Nachricht springen“ neben der Zahl.
    .mention = Nachrichtenlink
    .mention-hint = Der Link der Nachricht neben der Zahl, den Discord mit dem Namen des Kanals zeigt.
starboard-links-as-text = Links als Text
    .hint = Der Post lässt Linkvorschauen weg und behält die Links in seinem Text.
starboard-reupload-attachments = Anhänge neu hochladen
    .hint = Der Post kopiert Dateien bis zur Upload-Grenze; größere bleiben Links.
starboard-post-limits =
    .content = Textlänge
    .content-hint = Längerer Text wird nach so vielen Zeichen gekürzt.
    .images = Bilder
    .images-hint = Ein Post zeigt höchstens so viele Bilder, Videos und Sticker.
    .embeds = Embeds
    .embeds-hint = Ein Post zeigt höchstens so viele Linkvorschauen und Embeds.
starboard-post-limits-range = „{ $limit }“ nimmt eine Zahl von { $lowest } bis { $highest }, nicht { $value }.
    .title = Zahl außerhalb des Bereichs
    .hint = Gib eine Zahl in diesem Bereich ein.

starboard-tiers =
    .title = Stufen
    .subtitle = Wie Posts mit wachsender Zahl ihr Emoji und ihre Farbe wechseln.
    .from = { $count ->
        [one] Ab { $count } Reaktion
       *[other] Ab { $count } Reaktionen
    }
    .board-emoji = Board-Emoji
    .bot-color = Bot-Farbe
    .inherited = ab { $count }
    .none = Noch keine Stufen. Eine Stufe setzt ab einer Zahl Emoji, Farbe oder beides.
starboard-tier-not-an-emoji = { $piece } kann ich nicht als Emoji zeigen.
    .title = Kein Emoji, das ich zeigen kann
    .hint = Nimm ein normales Emoji oder ein eigenes Emoji dieses Servers.
starboard-tier-emojis = Das sind { $count } Emojis, eine Stufe zeigt aber nur eins.
    .title = Ein Emoji pro Stufe
    .hint = Lass das stehen, das Posts zeigen sollen.
starboard-tier-color = { $value } kann ich nicht als Farbe lesen.
    .title = Keine Farbe
    .hint = Gib sie als #RRGGBB ein, zum Beispiel #EF9F27.
starboard-tier-empty = Eine Stufe braucht ein Emoji, eine Farbe oder beides.
    .title = Nichts zu zeigen
    .hint = Füll mindestens eins davon aus.
starboard-tier-twice = Eine andere Stufe beginnt schon bei { $threshold }.
    .title = Stufe gibt es schon
    .hint = Bearbeite diese Stufe oder wähle eine andere Zahl.
starboard-tier-limit = Das Board hat schon 10 Stufen, mehr nimmt es nicht.
    .title = Zu viele Stufen
    .hint = Entferne zuerst eine Stufe, indem du ihre Zahl leerst.

starboard-language =
    .title = Sprache
    .subtitle = Die Sprache, in der ich Nachrichten schreibe, die alle auf dem Server sehen.
    .current = Serversprache
    .flag = 🇩🇪
    .panel = Dieses Panel bleibt in deiner eigenen Discord-Sprache.

starboard-overview =
    .title = Starboard-Einstellungen
    .subtitle = So arbeitet das Starboard auf diesem Server. Öffne einen Bereich, um ihn zu ändern.
    .open = Öffnen

starboard-panel =
    .back = Zurück zur Übersicht
    .channel = Board-Kanal wählen
    .numbers = Zahlen ändern
    .emojis = Emojis ändern
    .language = Sprache wählen
    .on-post-deleted = Umgang mit gelöschten Posts wählen
    .react-on-post = Reaktionen auf Posts wählen
    .post-style = Art der Posts wählen
    .name-style = Namen für Posts wählen
    .jump-link = Link zur Nachricht wählen
    .limits = Grenzen ändern
    .add-tier = Stufe hinzufügen
    .edit-tier = Bearbeiten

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
starboard-post-modal =
    .title = Grenzen ändern
    .range = { $lowest } bis { $highest }
starboard-tier-modal =
    .add-title = Stufe hinzufügen
    .edit-title = Stufe bearbeiten
    .threshold = Ab wie vielen Reaktionen
    .remove-label = Ab wie vielen Reaktionen (leer: entfernen)
    .emoji = Emoji
    .emoji-hint = Leer: das Emoji einer tieferen Stufe, sonst das Board-Emoji
    .color = Farbe
    .color-hint = #RRGGBB, zum Beispiel #EF9F27; leer: die einer tieferen Stufe, sonst die Bot-Farbe

starboard-reset = Damit schaltest du das Starboard aus und löschst seine Einstellungen: den Board-Kanal, die Emojis und wie viele Reaktionen eine Nachricht braucht.
    .title = Starboard zurücksetzen?
    .warning = Das lässt sich nicht rückgängig machen. Posts, die schon auf dem Board sind, bleiben.
    .confirm = Starboard zurücksetzen
    .cancel = Abbrechen
    .modal = Starboard zurücksetzen
    .input = Gib zur Bestätigung den Servernamen ein
starboard-reset-not-reset = Der Name passt nicht zu diesem Server, deshalb bleibt das Starboard, wie es ist.
    .title = Nichts zurückgesetzt
    .hint = Gib den Servernamen so ein, wie Discord ihn zeigt.
starboard-reset-done = Das Starboard ist aus und seine Einstellungen sind gelöscht.
    .title = Starboard zurückgesetzt
    .hint = Mit { $board } richtest du es wieder ein.
starboard-reset-unconfirmed = Ich konnte meine Daten nicht erreichen, um das abzuschließen, und weiß deshalb nicht, ob zurückgesetzt wurde.
    .title = Zurücksetzen nicht bestätigt
    .hint = Prüfe es in einer Minute mit { $reset }.
starboard-reset-kept = Nichts wurde geändert.
    .title = Starboard bleibt

starboard-error-emoji = Dieses Emoji kann ich für das Board nicht verwenden.
    .title = Emoji nicht angenommen
    .hint = Wähle ein anderes.
starboard-error-threshold = Diese Anzahl an Reaktionen nimmt das Board nicht an.
    .title = Anzahl nicht angenommen
    .hint = Wähle eine Zahl von 1 bis 1000.
starboard-error-setting = Einen dieser Werte nimmt das Starboard nicht an.
    .title = Einstellung nicht angenommen
    .hint = Ändere ihn und versuch es noch einmal.
starboard-error-limit = Das ist mehr, als das Starboard fasst: höchstens 10 Emojis insgesamt.
    .title = Zu viele
    .hint = Wähle weniger.

starboard-post =
    .title = Post
    .subtitle = Wie Posts aussehen: Kopie oder Weiterleitung, Name, Link, Grenzen.
    .jump = Zur Nachricht springen
    .avatar = Avatar von { $author }
    .reply = Antwort auf { $author }
    .forwarded = Weitergeleitet
    .from = Von { $author }
