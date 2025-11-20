# LinkedIn Carousel Auto-Post Workflow Setup

## Übersicht

Dieser n8n Workflow erkennt automatisch neue Blogposts auf WordPress und erstellt daraus swipeable LinkedIn Carousel Posts mit dem helperpdf Service.

## Workflow-Ablauf

```
1. Schedule Trigger (stündlich)
   ↓
2. Get Latest WordPress Post
   ↓
3. Check & Extract Post Data
   ↓
4. If New Post?
   ├─→ Ja: Weiter mit Carousel-Generierung
   └─→ Nein: Ende
   ↓
5. Get Featured Image URL
   ↓
6. Generate Carousel Slides (helperpdf Service)
   ↓
7. Convert Slides to Binary
   ↓
8. Upload to LinkedIn (für jedes Slide)
   ↓
9. Aggregate All Assets
   ↓
10. Create LinkedIn Post (Carousel)
   ↓
11. Save Last Processed ID
```

## Setup-Anleitung

### 1. helperpdf Service auf Railway deployen

1. Push zu GitHub (falls noch nicht geschehen)
2. Auf Railway deployen: `https://railway.app`
3. URL notieren: `https://your-helperpdf-app.railway.app`

### 2. n8n Workflow importieren

1. Öffne n8n
2. Klicke auf "Import from File"
3. Wähle `linkedin-carousel-workflow.json`
4. Workflow wird importiert

### 3. Konfiguration anpassen

#### A. helperpdf Service URL
- Node: **"Generate Carousel Slides"**
- URL ändern: `https://YOUR-HELPERPDF-APP.railway.app/generate-carousel`
- Ersetze `YOUR-HELPERPDF-APP` mit deiner Railway URL

#### B. LinkedIn Credentials
- Node: **"Register LinkedIn Upload"**
- LinkedIn OAuth2 Credentials hinzufügen/konfigurieren
- Person URN anpassen: `urn:li:person:YOUR_PERSON_URN`

- Node: **"Upload Image to LinkedIn"**
- Gleiche LinkedIn Credentials verwenden

- Node: **"Create LinkedIn Post"**
- Gleiche LinkedIn Credentials verwenden
- Person URN anpassen

#### C. WordPress URL (falls anders)
- Node: **"Get Latest WordPress Post"**
- URL anpassen falls deine WordPress-Installation woanders ist

- Node: **"Get Featured Image URL"**
- Gleiche WordPress-URL verwenden

#### D. Last Processed ID Storage (Optional)
- Node: **"Get Last Processed ID"**
- Initialwert: `0` (startet mit dem neuesten Post)
- Für Production: Externes Storage nutzen (z.B. n8n Workflow Data, Database, etc.)

- Node: **"Store Last ID (Optional)"**
- Optional: Kann entfernt werden wenn du n8n's interne Storage nutzt
- Oder anpassen für dein Storage-System

### 4. Testen

1. **Manuell testen:**
   - Klicke auf "Execute Workflow"
   - Prüfe ob alle Nodes erfolgreich sind

2. **Mit echtem Post testen:**
   - Erstelle einen neuen WordPress Post
   - Warte bis Schedule Trigger läuft (oder manuell auslösen)
   - Prüfe ob Carousel generiert wird

3. **LinkedIn Post prüfen:**
   - Schaue auf LinkedIn ob der Post erstellt wurde
   - Prüfe ob alle Slides vorhanden sind

## Wichtige Hinweise

### PDF URL Format
Der Workflow erwartet, dass die PDF-URL im Format `?pdf=POST_ID` ist.
Falls dein Format anders ist, passe den Code in **"Check & Extract Post Data"** an:

```javascript
// Aktuell:
const pdfUrl = postLink.includes('?pdf=') ? postLink : `${postLink}?pdf=${postId}`;

// Falls dein Format anders ist, z.B.:
const pdfUrl = `${postLink}/pdf`; // oder was auch immer dein Format ist
```

### Featured Image
- Falls ein Post kein Featured Image hat, wird `featured_image_url` leer sein
- Der helperpdf Service kann trotzdem Slides generieren (ohne Bild auf Slide 1)

### LinkedIn Rate Limits
- LinkedIn hat Rate Limits für API-Calls
- Bei vielen Slides kann es länger dauern
- Timeout in **"Generate Carousel Slides"** ist auf 120 Sekunden gesetzt

### Error Handling
- **"Get Featured Image URL"** hat `onError: continueRegularOutput` - läuft weiter auch wenn kein Bild gefunden wird
- **"Store Last ID (Optional)"** hat `onError: continueRegularOutput` - optionales Storage

## Troubleshooting

### Workflow läuft nicht automatisch
- Prüfe Schedule Trigger Konfiguration
- Prüfe ob Workflow aktiviert ist

### Keine Slides generiert
- Prüfe helperpdf Service URL
- Prüfe ob Service läuft: `https://your-app.railway.app/health`
- Prüfe Logs in Railway

### LinkedIn Upload fehlgeschlagen
- Prüfe LinkedIn Credentials
- Prüfe Person URN Format
- Prüfe LinkedIn API Status

### Gleicher Post wird mehrfach verarbeitet
- Prüfe "Get Last Processed ID" Node
- Prüfe ob Last ID korrekt gespeichert wird
- Initialisiere mit aktueller Post-ID um alte Posts zu überspringen

## Erweiterte Konfiguration

### Custom Hashtags
In **"Create LinkedIn Post"** Node kannst du Hashtags anpassen:

```javascript
"text": $('Check & Extract Post Data').item.json.title + 
        "\n\nRead the full article: " + 
        $('Check & Extract Post Data').item.json.post_link + 
        "\n\n#AI #Innovation #Tech" // ← Hier anpassen
```

### Slide-Anzahl limitieren
Im helperpdf Service kannst du die maximale Slide-Anzahl anpassen (aktuell 3-7).

### Schedule Frequency
Im **"Schedule Trigger"** Node kannst du die Häufigkeit anpassen:
- Stündlich (aktuell)
- Alle 30 Minuten
- Täglich
- etc.

## Support

Bei Problemen:
1. Prüfe n8n Execution Logs
2. Prüfe Railway Logs für helperpdf Service
3. Teste helperpdf Endpoint direkt: `POST /generate-carousel`

