"""Swedish translations of the user interface strings (English source text as keys)."""

SV: dict[str, str] = {
    # window, sidebar, status
    "Magnetic keyboard settings": "Inställningar för magnetiska tangentbord",
    "Connecting...": "Ansluter...", "Connecting": "Ansluter",
    "Restore factory settings": "Återställ fabriksinställningar",
    "Read device configuration": "Läs in från tangentbordet",
    "Ready": "Klar", "Not connected": "Inte anslutet", "Profile": "Profil", "Profile {n}": "Profil {n}",
    "Open Hallboard": "Öppna Hallboard", "Quit": "Avsluta", "Error: {msg}": "Fel: {msg}",
    "Working...": "Arbetar...", "Working: {what}": "Arbetar: {what}",
    "Keyboard not found ({msg}). Plug it in with the USB cable and click Read device configuration.":
        "Hittar inget tangentbord ({msg}). Anslut det med USB-kabeln och klicka på Läs in från tangentbordet.",
    "(simulated keyboard)": "(simulerat tangentbord)", "Firmware V{fw:X}": "Firmware V{fw:X}",
    "Simulated keyboard": "Simulerat tangentbord", "USB": "USB", "none": "ingen",
    "No keyboard connected": "Inget tangentbord anslutet", "{what}: done": "{what}: klart",
    "Keyboard settings": "Tangentbordsinställningar", "Fn layer": "Fn-lager", "Macro editor": "Makroredigerare",
    "Display": "Skärm", "Lighting": "Belysning", "Light sync": "Ljussynk", "Local configuration": "Lokal konfiguration",
    "More": "Mer",
    # session messages
    "settings": "inställningar", "key maps": "tangentlayouter", "Fn layers": "Fn-lager", "fn layers": "Fn-lager",
    "magnetic switches": "magnetiska brytare", "macro": "makro", "per-key pictures": "bilder per tangent",
    "done": "klart", "Remap {n} key(s)": "Ändra {n} tangent(er)", "Reset {n} key(s)": "Återställ {n} tangent(er)",
    "Fn layer: {n} key(s)": "Fn-lager: {n} tangent(er)",
    "Magnetic switches: {n} key(s)": "Magnetiska brytare: {n} tangent(er)",
    "the keyboard did not accept key {pos}": "tangentbordet tog inte emot tangent {pos}",
    "magnetism write failed": "skrivningen av brytarinställningarna misslyckades",
    "settings write failed": "skrivningen av inställningarna misslyckades",
    "light write failed": "skrivningen av belysningen misslyckades",
    "factory reset not accepted": "fabriksåterställningen togs inte emot",
    "Advanced key": "Avancerad tangent", "Snap pair": "Snap-par", "Settings": "Inställningar", "Light": "Belysning",
    "Back to a normal key": "Tillbaka till vanlig tangent",
    # dialogs
    "RESET": "ÅTERSTÄLL", "Travel calibration": "Kalibrera nedtryckning", "Start calibration": "Starta kalibrering",
    "Measuring the rest position, do not touch the keyboard...":
        "Mäter viloläget, rör inte tangentbordet...",
    "%v of %m keys calibrated": "%v av %m tangenter kalibrerade", "Finish": "Klar",
    "Now press every key to the bottom and hold it for a second.":
        "Tryck nu ner varje tangent i botten och håll den en sekund.",
    "Live travel test": "Testa nedtryckning", "Start": "Starta", "Stop": "Stoppa", "Close": "Stäng",
    "Calibrate after you change switches, after a firmware update, or when keys trigger at the wrong depth. Use the USB cable: over a wireless connection the keyboard sends no progress.":
        "Kalibrera när du har bytt brytare, efter en firmwareuppdatering eller när tangenter reagerar på fel djup. "
        "Använd USB-kabeln: trådlöst skickar tangentbordet inga framsteg.",
    "Step 1: take your hands off the keyboard. Hallboard first measures the rest position of every switch (2 seconds).\nStep 2: press every key slowly all the way down and hold it for about a second, until it turns green.\nStep 3: click Finish.":
        "Steg 1: ta bort händerna från tangentbordet. Hallboard mäter först viloläget för varje brytare (2 sekunder).\n"
        "Steg 2: tryck långsamt ner varje tangent hela vägen och håll den ungefär en sekund, tills den blir grön.\n"
        "Steg 3: klicka på Klar.",
    "Calibration": "Kalibrering", "the keyboard did not accept the command": "tangentbordet tog inte emot kommandot",
    "Every key is calibrated. Click Finish.": "Alla tangenter är kalibrerade. Klicka på Klar.",
    "press": "tryck", "release": "släpp",
    "Press any key. The bar shows how deep the key you press is, as the keyboard reports it. The keyboard drawing shows every key at once.":
        "Tryck på valfri tangent. Stapeln visar hur djupt tangenten du trycker är nere, som tangentbordet rapporterar "
        "det. Ritningen visar alla tangenter samtidigt.",
    "This erases every key map, Fn layer, magnetic switch setting, macro and light setting on the keyboard, in all three profiles. It cannot be undone. Save a backup on the Local configuration page first if you want to keep anything.":
        "Det här raderar alla tangentlayouter, Fn-lager, brytarinställningar, makron och ljusinställningar på "
        "tangentbordet, i alla tre profilerna. Det går inte att ångra. Spara en säkerhetskopia under Lokal "
        "konfiguration först om du vill behålla något.",
    "Cancel": "Avbryt", "OK": "OK", "Calibration failed: {msg}": "Kalibreringen misslyckades: {msg}",
    "Calibration finished, {n} keys were not pressed": "Kalibreringen klar, {n} tangenter trycktes inte",
    "Type {word} to confirm:": "Skriv {word} för att bekräfta:",
    # display
    "No image loaded.": "Ingen bild inläst.", "Crop": "Beskärning", "Whole image (black bars)": "Hela bilden (svarta kanter)",
    "Fill the screen (crop)": "Fyll skärmen (beskär)", "Fit": "Anpassa", "Zoom": "Zoom", "Horizontal": "Vågrätt",
    "Vertical": "Lodrätt", "Write to the screen": "Skriv till skärmen", "Still image": "Stillbild",
    "Animation": "Animation", "Write as": "Skriv som", "Layer": "Lager", "Image interval": "Bildintervall",
    "Write to keyboard": "Skriv till tangentbordet", "Screen settings": "Skärminställningar", "Clock": "Klocka",
    "English": "Engelska", "Chinese": "Kinesiska", "Screen language": "Skärmens språk",
    "Show this computer's system info on the screen": "Visa datorns systeminformation på skärmen",
    "Update every": "Uppdatera var", "Network unit": "Nätverksenhet", "Load image or GIF": "Läs in bild eller GIF",
    "Images (*.png *.jpg *.jpeg *.gif *.webp *.bmp)": "Bilder (*.png *.jpg *.jpeg *.gif *.webp *.bmp)",
    "Preview (what the screen will show)": "Förhandsvisning (det skärmen kommer att visa)",
    "Load image or GIF...": "Läs in bild eller GIF...", "Clear screen...": "Töm skärmen...",
    "Sync clock with this computer": "Ställ klockan efter datorn", "Apply": "Verkställ",
    "Screen upload": "Skärmöverföring", "Clear screen": "Töm skärmen",
    "Erase every image and animation stored on the screen? This takes up to a minute and cannot be undone.":
        "Radera alla bilder och animationer som finns på skärmen? Det tar upp till en minut och går inte att ångra.",
    "Clock synced": "Klockan ställd", "{name}: {w} x {h}, {n} frame(s)": "{name}: {w} x {h}, {n} bildruta(or)",
    "Screen erased": "Skärmen tömd",
    "The erase is still running on the keyboard; wait a moment before writing":
        "Raderingen pågår fortfarande i tangentbordet; vänta en stund innan du skriver",
    "CPU {cpu} %, {temp} C, memory {mu} of {mt} GB, disk {df} of {dt} GB free":
        "CPU {cpu} %, {temp} C, minne {mu} av {mt} GB, disk {df} av {dt} GB ledigt",
    "Static layer {n}": "Stillbildslager {n}",
    "An animation has 2 to {n} frames. Still images go to one of five layers; switch between them on the keyboard.":
        "En animation har 2 till {n} bildrutor. Stillbilder hamnar i ett av fem lager; byt mellan dem på tangentbordet.",
    "Screen updated ({n} frame(s))": "Skärmen uppdaterad ({n} bildruta(or))",
    "System info stopped: {err}": "Systeminformationen stoppades: {err}",
    "Cannot open {file}: {err}": "Kan inte öppna {file}: {err}", "Writing to the screen": "Skriver till skärmen",
    "Erasing": "Raderar",
    # fn page
    "The small text is what Fn plus the key does. Grey keys are system keys and cannot be changed here.":
        "Den lilla texten är vad Fn plus tangenten gör. Grå tangenter är systemtangenter och kan inte ändras här.",
    "Layer for": "Lager för", "Clear selection": "Avmarkera", "Reset selected keys": "Återställ markerade",
    "Click a key: you choose what Fn plus that key does.": "Klicka på en tangent: du väljer vad Fn plus tangenten gör.",
    "Select one or more keys first": "Markera en eller flera tangenter först", "Windows": "Windows", "Mac": "Mac",
    "Give the selected keys their default Fn function back": "Ge de markerade tangenterna deras Fn-funktion tillbaka",
    "Fn + {key} now does: {action}": "Fn + {key} gör nu: {action}", "{n} keys selected": "{n} tangenter markerade",
    # keyboard page
    "Selected keys": "Markerade tangenter", "All keys": "Alla tangenter", "Travel": "Nedtryckning",
    "Separate release point": "Egen släpppunkt", "Rapid trigger": "Rapid trigger",
    "Rapid trigger on": "Rapid trigger på", "Dead zones and switch": "Dödzoner och brytare",
    "How far from the bottom the key counts as released.": "Hur långt från botten tangenten räknas som släppt.",
    "Travel ignored at the start of the press.": "Nedtryckning som ignoreras i början av tryckningen.",
    "Choose...": "Välj...", "Apply to the selected key": "Verkställ på markerad tangent",
    "Trigger point": "Utlösningspunkt", "Binding": "Funktion",
    "Pressed past the trigger point": "Nedtryckt förbi utlösningspunkten", "Bottom (3.2 mm)": "Botten (3,2 mm)",
    "Released from the bottom": "Släppt från botten", "Released past the trigger point": "Släppt förbi utlösningspunkten",
    "Hold action": "Funktion vid hållning", "Tap action": "Funktion vid tryck", "When held": "När den hålls",
    "When tapped": "När den trycks kort", "Hold time": "Hålltid",
    "Long press (latched key stays held)": "Långt tryck (låst tangent hålls nere)",
    "Rapid fire (latched key repeats)": "Snabbeld (låst tangent upprepas)", "Variant": "Variant",
    "TGL binding": "TGL-funktion", "Pair the selected key with": "Para ihop markerad tangent med",
    "Keyboard": "Tangentbord", "System mode": "Systemläge", "Detect the system automatically": "Känn av systemet automatiskt",
    "Report rate": "Rapportfrekvens", "Anti-mistouch": "Skydd mot feltryck",
    "Rapid trigger stability": "Stabilitet för rapid trigger", "Swap WASD and the arrow keys": "Byt WASD och piltangenterna",
    "Sleep (wireless)": "Viloläge (trådlöst)", "Bluetooth: light off after": "Bluetooth: släck efter",
    "2.4 GHz: light off after": "2,4 GHz: släck efter", "Bluetooth: deep sleep after": "Bluetooth: djupvila efter",
    "2.4 GHz: deep sleep after": "2,4 GHz: djupvila efter", "Custom keys": "Egna tangenter",
    "Magnetic switches": "Magnetiska brytare", "Advanced keys": "Avancerade tangenter", "Other settings": "Övrigt",
    "Click a key on the keyboard above (Ctrl+click or drag to select several).":
        "Klicka på en tangent ovan (Ctrl+klick eller dra för att markera flera).",
    "'While held' cannot be used on the knob": "'Medan den hålls' går inte att använda på ratten",
    "Apply to": "Gäller", "Actuation point": "Aktiveringspunkt", "Press sensitivity": "Känslighet vid tryck",
    "Release sensitivity": "Känslighet vid släpp", "Bottom dead zone": "Dödzon i botten", "Top dead zone": "Dödzon upptill",
    "Switch type": "Brytartyp",
    "Select one or more keys first (the knob has no magnetic switch)":
        "Markera en eller flera tangenter först (ratten har ingen magnetisk brytare)",
    "Advanced keys work on one key at a time. Click a key on the keyboard above.":
        "Avancerade tangenter ställs in en i taget. Klicka på en tangent ovan.",
    "Each binding row can fire at four points of one key press. 'Hold to next stage' keeps the binding pressed until the next point.":
        "Varje rad kan utlösas vid fyra punkter under ett tryck. 'Håll till nästa steg' håller funktionen nere till "
        "nästa punkt.",
    "Shorter than the hold time sends the tap action, longer sends the hold action. Stored in steps of 10 ms.":
        "Kortare än hålltiden skickar tryckfunktionen, längre skickar hållfunktionen. Sparas i steg om 10 ms.",
    "A tap switches continuous triggering on or off, holding works like a normal key.":
        "Ett kort tryck slår på eller av upprepad utlösning, att hålla fungerar som en vanlig tangent.",
    "When both keys of a pair are held, only the one pressed last counts (for example A and D in games). A key can be in one pair only.":
        "När båda tangenterna i ett par hålls räknas bara den som trycktes sist (till exempel A och D i spel). En "
        "tangent kan bara ingå i ett par.",
    "Key 1": "Tangent 1", "Key 2": "Tangent 2", "Remove": "Ta bort", "No key selected": "Ingen tangent markerad",
    "Select a key first": "Markera en tangent först",
    "0 means never. The keyboard stores seconds; Hallboard shows whole minutes.":
        "0 betyder aldrig. Tangentbordet sparar sekunder; Hallboard visar hela minuter.",
    "Undo changes": "Ångra ändringar", "Select all": "Markera alla",
    "Give the selected keys their factory function back": "Ge de markerade tangenterna deras fabriksfunktion tillbaka",
    "Selected keys: {n}": "Markerade: {n}",
    "The release point must be above the bottom dead zone": "Släpppunkten måste ligga ovanför dödzonen i botten",
    "DKS (dynamic keystroke)": "DKS (dynamiskt tryck)", "MT (hold / tap)": "MT (håll / tryck)",
    "TGL (toggle)": "TGL (växla)", "Snap (SOCD)": "Snap (SOCD)", "{key}: {mode}": "{key}: {mode}", "Off": "Av",
    "DKS binding {n}": "DKS-funktion {n}", "Choose both a hold and a tap action": "Välj både en håll- och en tryckfunktion",
    "{key} now does: {action}": "{key} gör nu: {action}", "Choose a binding": "Välj en funktion",
    "A snap pair needs two different keys": "Ett snap-par behöver två olika tangenter",
    "{key} is already in a pair, remove that pair first": "{key} ingår redan i ett par, ta bort det paret först",
    "Changed key": "Ändrad tangent", "Disabled key": "Avstängd tangent", "off": "av",
    "The small number is the actuation point in mm.": "Den lilla siffran är aktiveringspunkten i mm.",
    "Normal": "Normal", "DKS": "DKS", "MT": "MT", "TGL": "TGL", "Snap": "Snap", "Nothing": "Inget", "Tap": "Tryck",
    "Hold to next stage": "Håll till nästa steg", "Hold past next stage": "Håll förbi nästa steg",
    "Mercury magnetic switch": "Mercury magnetisk brytare",
    "Phoenix Silent magnetic switch": "Phoenix Silent magnetisk brytare",
    "Gateron (unset / vendor default)": "Gateron (ej satt / tillverkarens standard)",
    # light
    "Effect": "Effekt", "Colour": "Färg", "Rainbow (many colours)": "Regnbåge (flera färger)", "Brightness": "Ljusstyrka",
    "Speed": "Hastighet", "Direction / variant": "Riktning / variant",
    "Shows the per-key picture chosen under Direction / variant. Paint it on the Per-key colours tab.":
        "Visar bilden som är vald under Riktning / variant. Måla den under fliken Färg per tangent.",
    "Plays the per-key animation written on the Per-key animation tab.":
        "Spelar animationen som skrevs under fliken Animation per tangent.",
    "Needs colours streamed from the computer, see Light sync.": "Behöver färger som skickas från datorn, se Ljussynk.",
    "Stretch": "Sträck ut", "Fill (crop)": "Fyll (beskär)", "Whole image": "Hela bilden", "from the GIF": "från GIF:en",
    "No animation loaded.": "Ingen animation inläst.", "Play preview": "Spela upp", "Stop preview": "Stoppa uppspelning",
    "Load GIF": "Läs in GIF", "Animations (*.gif *.webp *.png)": "Animationer (*.gif *.webp *.png)",
    "Main light": "Huvudbelysning", "Per-key colours": "Färg per tangent", "Per-key animation": "Animation per tangent",
    "Side light": "Sidobelysning", "Brush": "Pensel", "Fill all": "Fyll alla", "Clear all": "Släck alla",
    "From image...": "Från bild...",
    "Click or drag over keys to paint. Right click takes a key's colour.":
        "Klicka eller dra över tangenter för att måla. Högerklick hämtar en tangents färg.",
    "Read from keyboard": "Läs från tangentbordet", "Write and show": "Skriv och visa", "Image": "Bild",
    "Read picture": "Läs bild", "Per-key picture": "Bild per tangent", "Load GIF...": "Läs in GIF...",
    "Frame time": "Tid per bildruta", "{name}: {n} frame(s)": "{name}: {n} bildruta(or)", "Picture {n}": "Bild {n}",
    "Choose a colour": "Välj en färg",
    "Static": "Fast", "Breathing": "Andning", "Spectrum cycle": "Färgskiftning", "Wave": "Våg", "Right": "Höger",
    "Left": "Vänster", "Ripple": "Ringar", "Raindrop": "Regndroppar", "Snake": "Orm", "Zigzag": "Sicksack",
    "Spiral": "Spiral", "Reactive": "Reagerar på tryck", "Reactive off": "Släcks vid tryck", "Converge": "Samlas",
    "Sine wave": "Sinusvåg", "Kaleidoscope": "Kalejdoskop", "Outward": "Utåt", "Inward": "Inåt", "Line wave": "Linjevåg",
    "Laser": "Laser", "Circle wave": "Cirkelvåg", "Counter-clockwise": "Moturs", "Clockwise": "Medurs",
    "Dazzle": "Glitter", "Rain down": "Regn", "Meteor": "Meteor", "Picture 1": "Bild 1", "Picture 2": "Bild 2",
    "Picture 3": "Bild 3", "Picture 4": "Bild 4", "Picture 5": "Bild 5", "Music (keyboard)": "Musik (tangentbordet)",
    "Upright": "Stående", "Separate": "Isär", "Intersect": "Korsande", "Screen colour": "Skärmfärg", "Up": "Upp",
    "Down": "Ner",
    # local
    "Save": "Spara", "Load and apply": "Läs in och verkställ", "No file loaded.": "Ingen fil inläst.",
    "A configuration file holds everything on the keyboard: all three profiles with their key maps and magnetic switch settings, both Fn layers, the macro, the lights, the per-key pictures and the device settings. Files stay on this computer.":
        "En konfigurationsfil innehåller allt på tangentbordet: alla tre profilerna med tangentlayouter och "
        "brytarinställningar, båda Fn-lagren, makrot, belysningen, bilderna per tangent och enhetsinställningarna. "
        "Filerna stannar på den här datorn.",
    "Reads everything from the keyboard and saves it as a JSON file. Reading the magnetic switches switches through the profiles and back.":
        "Läser allt från tangentbordet och sparar det som en JSON-fil. För att läsa brytarinställningarna byter "
        "tangentbordet genom profilerna och tillbaka.",
    "Save device configuration...": "Spara tangentbordets konfiguration...", "Export a backup...": "Exportera en säkerhetskopia...",
    "Load configuration file...": "Läs in konfigurationsfil...", "Save device configuration": "Spara tangentbordets konfiguration",
    "Export a backup": "Exportera en säkerhetskopia", "Backup": "Säkerhetskopia",
    "Load configuration file": "Läs in konfigurationsfil", "Choose at least one part": "Välj minst en del",
    "Configuration written. Reading the keyboard again.": "Konfigurationen skriven. Läser tangentbordet igen.",
    "Write configuration": "Skriv konfiguration",
    "{file}\nSaved {when}, firmware V{fw:X}, {n} profile(s)": "{file}\nSparad {when}, firmware V{fw:X}, {n} profil(er)",
    "Saved {file}": "Sparade {file}", "Cannot use {file}: {err}": "Kan inte använda {file}: {err}",
    "Replace these parts of the keyboard's configuration?\n\n{parts}": "Ersätta de här delarna av tangentbordets konfiguration?\n\n{parts}",
    "Device settings": "Enhetsinställningar", "Main and side light": "Huvud- och sidobelysning",
    "Key maps of all profiles": "Tangentlayouter i alla profiler",
    "Magnetic switches of all profiles": "Magnetiska brytare i alla profiler",
    "Fn layers (Windows and Mac)": "Fn-lager (Windows och Mac)", "Per-key pictures": "Bilder per tangent",
    # macro
    "Press and release": "Tryck och släpp", "Press only": "Bara tryck", "Release only": "Bara släpp", "Action": "Handling",
    "Delay after": "Paus efter", "Record": "Spela in", "Repeat count": "Antal upprepningar",
    "Same delay for every event": "Samma paus efter varje händelse", "Fixed delay": "Fast paus", "Extra delay": "Extra paus",
    "Save to keyboard": "Spara i tangentbordet", "Mouse move {dx}, {dy}": "Musrörelse {dx}, {dy}",
    "Recording: type here. Mouse buttons clicked in this box are recorded too.":
        "Spelar in: skriv här. Musknappar som klickas i rutan spelas också in.",
    "Press Record, then type in this box.": "Tryck på Spela in och skriv sedan i den här rutan.",
    "Mouse button": "Musknapp", "Key": "Tangent",
    "This keyboard's firmware keeps only one macro. Hallboard always stores it in macro slot 1; macros written to other slots are lost. Every key bound to a macro plays this one.":
        "Tangentbordets firmware sparar bara ett makro. Hallboard lägger det alltid på makroplats 1; makron som "
        "skrivs till andra platser försvinner. Alla tangenter med makro spelar det här.",
    "Add key": "Lägg till tangent", "Add mouse button": "Lägg till musknapp", "Edit": "Ändra", "Delete": "Ta bort",
    "Clear": "Rensa", "Event": "Händelse", "Delay after (ms)": "Paus efter (ms)", "Use the fixed delay now": "Använd den fasta pausen nu",
    "Add delay after the selected event": "Lägg till paus efter markerad händelse", "Memory used": "Använt minne",
    "The repeat count is used when a key plays the macro in 'Repeat' mode. Bind the macro to a key on the Keyboard settings page (Custom keys, Macro).":
        "Antalet upprepningar används när en tangent spelar makrot i läget 'Upprepa'. Koppla makrot till en tangent "
        "under Tangentbordsinställningar (Egna tangenter, Makro).",
    "Stop recording": "Stoppa inspelningen", "Read macro": "Läs makro", "Save macro": "Spara makro",
    "{key} down": "{key} ner", "{key} up": "{key} upp", "{n} of {max} bytes": "{n} av {max} byte",
    "macro write failed": "skrivningen av makrot misslyckades",
    "the keyboard did not keep the macro": "tangentbordet behöll inte makrot",
    "Macro saved and verified ({n} bytes)": "Makrot sparat och kontrollerat ({n} byte)",
    "Left button": "Vänster knapp", "Right button": "Höger knapp", "Middle button": "Mittenknapp",
    "Back button": "Bakåtknapp", "Forward button": "Framåtknapp",
    # more
    "Factory settings": "Fabriksinställningar", "Restore factory settings...": "Återställ fabriksinställningar...",
    "Hallboard": "Hallboard", "System language": "Systemets språk", "Language": "Språk", "Theme": "Tema",
    "Start at login (in the tray)": "Starta vid inloggning (i systemfältet)", "Show an icon in the tray": "Visa en ikon i systemfältet",
    "Closing the window keeps Hallboard in the tray": "När fönstret stängs ligger Hallboard kvar i systemfältet",
    "About": "Om", "The new language is used the next time Hallboard starts.": "Det nya språket används nästa gång Hallboard startar.",
    "Firmware updates are not part of Hallboard: a failed flash can make the keyboard unusable, and the vendor's update server needs its own app.":
        "Firmwareuppdateringar ingår inte i Hallboard: en misslyckad uppdatering kan göra tangentbordet obrukbart, "
        "och tillverkarens uppdateringsserver kräver deras egen app.",
    "Erases every profile, key map, Fn layer, magnetic switch setting, macro and light setting on the keyboard.":
        "Raderar alla profiler, tangentlayouter, Fn-lager, brytarinställningar, makron och ljusinställningar på tangentbordet.",
    "Hallboard {version}: open source settings for the Gamakay TK75 V5 magnetic keyboard on Linux. MIT license.\n\nHallboard is an independent project. It is not made by, endorsed by or affiliated with Gamakay or Rongyuan.\n\nNot included: firmware updates (a failed flash can brick the keyboard) and the vendor's online community and account (they need the vendor's servers and account).\n\nKnown firmware limit: only macro slot 1 keeps its data, so the keyboard holds one macro.":
        "Hallboard {version}: inställningar med öppen källkod för det magnetiska tangentbordet Gamakay TK75 V5 på "
        "Linux. MIT-licens.\n\nHallboard är ett fristående projekt. Det är inte gjort av, godkänt av eller knutet till "
        "Gamakay eller Rongyuan.\n\nIngår inte: firmwareuppdateringar (en misslyckad uppdatering kan förstöra "
        "tangentbordet) och tillverkarens nätgemenskap och konto (de kräver tillverkarens servrar och konto).\n\n"
        "Känd begränsning i firmware: bara makroplats 1 behåller sitt innehåll, så tangentbordet rymmer ett makro.",
    "yes": "ja", "no": "nej", "Starts at login": "Startar vid inloggning", "Does not start at login": "Startar inte vid inloggning",
    "Follow the system": "Följ systemet", "Light theme": "Ljust", "Dark theme": "Mörkt", "Model": "Modell", "Connection": "Anslutning",
    "Device id": "Enhets-id", "Firmware (USB)": "Firmware (USB)", "Firmware (wireless)": "Firmware (trådlöst)",
    "Firmware (screen)": "Firmware (skärm)", "Firmware (light)": "Firmware (belysning)",
    "Light sync support": "Stöd för ljussynk", "Active profile": "Aktiv profil",
    # sync
    "Music": "Musik", "Style": "Stil", "Changing colours": "Skiftande färger", "One colour": "En färg",
    "Start music sync": "Starta musiksynk", "Screen": "Skärm", "Area": "Område", "Start screen sync": "Starta skärmsynk",
    "Music sync running": "Musiksynken är igång", "Screen sync running": "Skärmsynken är igång",
    "Listens to what this computer plays (PipeWire or PulseAudio, through parec).":
        "Lyssnar på det datorn spelar (PipeWire eller PulseAudio, via parec).",
    "Averages the middle of the screen. On KDE Plasma Hallboard must be started from its installed menu entry to be allowed to take screenshots.":
        "Tar medelfärgen av skärmens mitt. I KDE Plasma måste Hallboard startas från sin menypost för att få ta "
        "skärmbilder.",
    "What is sent to the keys": "Det som skickas till tangenterna",
    "Experimental. The keyboard reports light sync support.": "Experimentellt. Tangentbordet säger att det stöder ljussynk.",
    "Experimental. This keyboard reports no light sync support, so the keys may not react. Stopping the sync puts your light settings back.":
        "Experimentellt. Tangentbordet säger att det inte stöder ljussynk, så tangenterna reagerar kanske inte. När "
        "synken stoppas återställs dina ljusinställningar.",
    "Stop music sync": "Stoppa musiksynk", "Stop screen sync": "Stoppa skärmsynk", "Whole screen": "Hela skärmen",
    "Light sync stopped: {err}": "Ljussynken stoppades: {err}", "Stopped. {n} frames were sent.": "Stoppad. {n} bildrutor skickades.",
    "Spectrum": "Spektrum", "Level bar": "Nivåstapel", "Circle": "Cirkel",
    # picker
    "Disabled": "Avstängd", "Clear choice": "Rensa valet", "Apply to selected keys": "Verkställ på markerade",
    "Clear function": "Töm funktion", "Disable key": "Stäng av tangent", "Nothing chosen yet.": "Inget valt ännu.",
    "Macro ({mode})": "Makro ({mode})", "Macro": "Makro", "M toggle": "M växla", "M hold": "M håll",
    "Choose up to 3 keys; they are pressed together in the order you pick them.":
        "Välj upp till 3 tangenter; de trycks tillsammans i den ordning du väljer dem.",
    "Bind the macro from the Macro editor page. This firmware keeps only one macro, so every macro key plays the same macro.":
        "Koppla makrot från Makroredigeraren. Den här firmwaren sparar bara ett makro, så alla makrotangenter spelar samma makro.",
    "Repeat: plays the number of times set in the macro. Toggle: press to start looping, press again to stop. While held: repeats as long as the key is down (not on the knob).":
        "Upprepa: spelar det antal gånger som anges i makrot. Växla: tryck för att börja upprepa, tryck igen för att "
        "sluta. Medan den hålls: upprepas så länge tangenten är nere (inte på ratten).",
    "A combination has at most 3 keys.": "En kombination har högst 3 tangenter.", "The key sends nothing.": "Tangenten skickar ingenting.",
    "Fn plus this key does nothing.": "Fn plus den här tangenten gör ingenting.", "Chosen: {label}": "Valt: {label}",
    "Combo keys": "Kombinationer", "Functions": "Funktioner", "Mouse": "Mus", "Basic characters": "Vanliga tecken",
    "Extended characters": "Fler tangenter", "Repeat": "Upprepa", "Toggle": "Växla", "While held": "Medan den hålls",
    "repeat": "upprepa", "toggle": "växla", "while held": "medan den hålls", "Mouse functions": "Musfunktioner",
    "Fn": "Fn", "Previous track": "Föregående spår", "Next track": "Nästa spår", "Play/Pause": "Spela/Pausa",
    "Mute": "Ljud av", "Volume up": "Volym upp", "Volume down": "Volym ner", "Media player": "Mediaspelare",
    "Calculator": "Kalkylator", "Mail": "E-post", "My computer": "Den här datorn", "Search": "Sök",
    "Browser home": "Webbläsarens startsida", "Screen brightness up": "Ljusare skärm", "Screen brightness down": "Mörkare skärm",
    "Refresh": "Uppdatera", "Zoom in": "Zooma in", "Zoom out": "Zooma ut", "Mouse right": "Höger musknapp",
    "Mouse left": "Vänster musknapp", "Mouse wheel click": "Klick med hjulet", "Wheel up": "Hjul upp",
    "Wheel down": "Hjul ner", "Mouse forward": "Mus framåt", "Mouse back": "Mus bakåt",
}
