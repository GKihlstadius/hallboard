# Hallboard: enkel guide

Så här ställer du in ditt Gamakay TK75 V5 på CachyOS, steg för steg. Det tar ungefär fem minuter. Fönstret är på svenska om datorn är det (ändra under **Mer**).

![Hallboard](docs/hb_keyboard_keys.png)

Hallboard är ett fristående projekt och har inget med Gamakay eller Rongyuan att göra.

## 1. Installera

1. Öppna **Konsole**: klicka på menyn nere till vänster och skriv `Konsole`.
2. Kopiera raderna nedan, klistra in dem i Konsole med **Ctrl+Shift+V** och tryck **Enter**:

   ```sh
   sudo pacman -Syu --needed git base-devel
   git clone https://github.com/GKihlstadius/hallboard
   cd hallboard
   makepkg -si
   ```

3. Skriv ditt lösenord när det frågas efter det (inget syns medan du skriver, det är normalt).
4. Svara **Y** och tryck **Enter** på frågorna som dyker upp.
5. **Dra ur tangentbordets USB-kabel och sätt i den igen.** Först då får Hallboard prata med tangentbordet.

Klart när det står `Finished making: hallboard`.

## 2. Starta

1. Öppna menyn, skriv **Hallboard** och starta programmet.
2. Hallboard läser in allt från tangentbordet av sig själv. Nere till vänster står **USB** och firmwareversionen när det är anslutet.
3. Står det **Inte anslutet**: kontrollera att kabeln sitter i, och klicka sedan på **Läs in från tangentbordet** uppe till höger.

Vill du bara titta runt utan tangentbord? Kör `hallboard --fake` i Konsole, då används ett låtsastangentbord.

## 3. Byt vad en tangent gör

1. Välj **Tangentbordsinställningar** till vänster och fliken **Egna tangenter**.
2. Välj profil uppe till höger (**Profil 1** till **Profil 3**). Tangentbordet har tre profiler som du byter mellan.
3. Klicka på tangenten i bilden. Håll **Ctrl** och klicka, eller dra en ruta, för att markera flera.
4. Välj vad den ska göra:
   - **Kombinationer**: upp till tre tangenter samtidigt, till exempel Vänster Ctrl och C.
   - **Makro**: spelar makrot (se steg 6).
   - **Funktioner**: volym, media, kalkylator med mera.
   - **Mus**: musknappar och hjulet.
   - **Stäng av tangent**: tangenten gör ingenting.
5. Klicka **Verkställ på markerade**. Ändrade tangenter blir blå, avstängda bruna.
6. **Återställ markerade** ger tangenten tillbaka sin vanliga funktion.

**Fn-lager** till vänster fungerar likadant, men bestämmer vad **Fn plus tangenten** gör, för Windows och Mac var för sig.

## 4. Magnetiska brytare

Under fliken **Magnetiska brytare**:

1. Markera tangenter (eller välj **Alla tangenter** överst).
2. **Aktiveringspunkt**: hur djupt tangenten ska tryckas innan den räknas. Lägre värde ger snabbare tangent.
3. **Rapid trigger på**: tangenten släpper och trycker igen så fort den rör sig, bra i spel. Ställ känsligheten med reglagen under.
4. **Dödzon i botten / upptill**: hur mycket av rörelsen i botten och i början som ignoreras.
5. Klicka **Verkställ**. Den lilla siffran på varje tangent är aktiveringspunkten i millimeter.
6. **Testa nedtryckning** visar live hur djupt du trycker.

Fliken **Avancerade tangenter** har DKS (flera funktioner på olika djup), MT (en funktion vid kort tryck och en annan när du håller), TGL (växla upprepning) och Snap (av två tangenter räknas den du tryckte sist, till exempel A och D).

## 5. Kalibrera

Gör det om tangenter reagerar konstigt eller efter att du bytt brytare:

1. Klicka **Kalibrera nedtryckning** (blå knapp till höger).
2. Klicka **Starta kalibrering** och **rör inte tangentbordet** i två sekunder.
3. Tryck sedan ner varje tangent hela vägen och håll en sekund. Tangenten blir grön när den är klar.
4. Klicka **Klar**.

## 6. Makro

Tangentbordet kan bara spara **ett makro**. Det är en begränsning i tangentbordets firmware, inte i Hallboard.

1. Välj **Makroredigerare**.
2. Klicka **Spela in**, klicka i den vita rutan och skriv det makrot ska göra. Klicka **Stoppa inspelningen**.
3. Ändra pauser genom att dubbelklicka på siffran, eller använd knapparna för att lägga till tangenter, musknappar och pauser.
4. Klicka **Spara i tangentbordet**.
5. Gå till **Tangentbordsinställningar**, markera en tangent, välj **Makro**, välj **Upprepa**, **Växla** eller **Medan den hålls** och klicka **Verkställ på markerade**.

## 7. Skärm och belysning

- **Skärm**: klicka **Läs in bild eller GIF...**, välj hur bilden ska beskäras och klicka **Skriv till tangentbordet**. Här ställer du också klockan och kan visa datorns CPU och minne på skärmen.
- **Belysning**: välj effekt, färg, ljusstyrka och hastighet; ändringen syns direkt. Under **Färg per tangent** målar du egna färger på tangenterna och klickar **Skriv och visa**.
- **Ljussynk** (experimentellt) låter tangenterna följa musiken eller skärmen. TK75 säger själv att den inte stöder det, så det är inte säkert att något händer.

## 8. Spara dina inställningar

1. Välj **Lokal konfiguration**.
2. **Spara tangentbordets konfiguration...** sparar allt i en fil.
3. **Läs in konfigurationsfil...** och sedan **Skriv till tangentbordet** lägger tillbaka det, till exempel efter en fabriksåterställning.

## 9. Ikonen vid klockan

Hallboard lägger en ikon vid klockan. **Högerklick** ger en meny där du byter profil. Vill du att den startar när du loggar in: gå till **Mer** och kryssa i **Starta vid inloggning**.

## Om något strular

| Problem | Gör så här |
|---|---|
| **Inte anslutet** | Använd USB-kabeln (inte trådlöst). Dra ur och sätt i kabeln, klicka **Läs in från tangentbordet**. |
| Fortfarande inte anslutet efter installationen | Kör `sudo udevadm control --reload` och dra ur och sätt i kabeln igen. |
| Allt blev fel | **Återställ fabriksinställningar** längst ner till vänster. Skriv ordet som efterfrågas för att bekräfta. |
| Firmwareuppdatering | Ingår inte i Hallboard, eftersom en misslyckad uppdatering kan förstöra tangentbordet. Använd tillverkarens app i Windows. |

## Uppdatera till en ny version

```sh
cd ~/hallboard && git pull && makepkg -si
```

## Ta bort

```sh
sudo pacman -R hallboard
rm -f ~/.config/autostart/hallboard-tray.desktop ~/.config/hallboard/hallboard.conf
```
