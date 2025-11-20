# PDF to Images Helper for n8n

Simple FastAPI service that converts PDFs to PNG images. Designed to be used with n8n workflows.

## 🚀 Deploy to Railway

1. **Push to GitHub:**
   ```bash
   cd /path/to/helperpdf
   git init
   git add .
   git commit -m "Initial commit"
   git remote add origin https://github.com/kimbo128/helperpdf.git
   git push -u origin main
   ```

2. **Deploy on Railway:**
   - Go to [Railway](https://railway.app)
   - Click "New Project" → "Deploy from GitHub repo"
   - Select `kimbo128/helperpdf`
   - Railway will auto-detect the Dockerfile and deploy!

3. **Get your URL:**
   - After deployment, Railway gives you a URL like: `https://your-app.railway.app`

## 📡 API Endpoints

### Health Check
```http
GET /
```

Returns service status and available endpoints.

### Generate LinkedIn Carousel
```http
POST /generate-carousel
Content-Type: application/json

{
  "title": "The Rise of Machine Unlearning",
  "post_content": "Full post content here...",
  "pdf_url": "https://arturmarkus.com/post?pdf=3103",
  "featured_image_url": "https://arturmarkus.com/wp-content/uploads/...",
  "llm_api_url": "https://coremind.up.railway.app/workflow/t4uHeQCGqEQTr9qr",
  "format": "jpg",
  "quality": 90
}
```

**Parameters:**
- `title` (required): Post title
- `post_content` (required): Full post content (HTML or plain text)
- `pdf_url` (required): URL to the PDF file
- `featured_image_url` (optional): URL to the featured/title image of the blog post
- `llm_api_url` (optional, default: coremind URL): URL to LLM API for content analysis
- `format` (optional, default: "jpg"): Output format - "png" or "jpg"
- `quality` (optional, default: 90): JPEG quality 1-100

**Response:**
```json
{
  "success": true,
  "total_slides": 5,
  "slides": [
    {
      "slide_number": 1,
      "slide_type": "title",
      "content": "The Rise of Machine Unlearning",
      "image_base64": "iVBORw0KGgoAAAANSUhEUgAA...",
      "mime_type": "image/jpeg",
      "size_bytes": 245678
    },
    ...
  ],
  "message": "Successfully generated 5 carousel slides"
}
```

**Slide Types:**
- `title`: First slide with featured image and title
- `content`: Middle slides with key points and insights
- `cta`: Last slide with "SHARE THIS POST :)" and QR code to PDF

### Convert PDF to Images
```http
POST /convert-pdf
Content-Type: application/json

{
  "pdf_url": "https://example.com/document.pdf",
  "dpi": 200,
  "width": 1080,
  "height": 1080,
  "format": "jpg",
  "quality": 90,
  "crop_mode": "smart_crop"
}
```

**Parameters:**
- `pdf_url` (required): URL of the PDF file to convert
- `dpi` (optional, default: 200): Resolution in Dots per Inch
- `width` (optional): Target width in pixels (maintains aspect ratio if height not set)
- `height` (optional): Target height in pixels
- `format` (optional, default: "png"): Output format - "png" or "jpg"
- `quality` (optional, default: 85): JPEG quality 1-100 (only used for JPG format)
- `crop_mode` (optional, default: "fit"): How to handle aspect ratio mismatch:
  - `"fit"`: Maintain aspect ratio, fit within dimensions (may add white padding)
  - `"crop"`: Crop to exact dimensions, centered
  - `"smart_crop"`: **Recommended for LinkedIn!** First page crops from top (shows title/header), other pages centered
  - `"center"`: Center crop for all pages
  - `"top"`: Always prefer top area (good for documents with headers)

**Response:**
```json
{
  "success": true,
  "total_pages": 5,
  "images": [
    {
      "page_number": 1,
      "image_base64": "iVBORw0KGgoAAAANSUhEUgAA...",
      "mime_type": "image/png",
      "size_bytes": 245678
    },
    ...
  ],
  "message": "Successfully converted 5 pages to images"
}
```

## 🔧 Use in n8n

### Method 1: HTTP Request Node

1. Add **HTTP Request** node
2. Configure:
   - **Method:** POST
   - **URL:** `https://your-app.railway.app/convert-pdf`
   - **Body:**
     ```json
     {
       "pdf_url": "{{ $json.pdf_url }}",
       "dpi": 200,
       "width": 1080,
       "height": 1080,
       "format": "jpg",
       "quality": 90,
       "crop_mode": "smart_crop"
     }
     ```

3. Add **Code** node to process response:
   ```javascript
   // Convert base64 images to n8n binary format
   const images = $input.item.json.images;
   
   return images.map((img, index) => ({
     json: {
       pageNumber: img.page_number,
       totalPages: $input.item.json.total_pages
     },
     binary: {
       data: {
         data: Buffer.from(img.image_base64, 'base64'),
         mimeType: img.mime_type,  // Automatically uses 'image/png' or 'image/jpeg'
         fileName: `page_${img.page_number}.${img.mime_type === 'image/jpeg' ? 'jpg' : 'png'}`
       }
     }
   }));
   ```

### Method 2: Direct in Workflow

Replace your Python Code node with HTTP Request to this service!

**Before (Python in n8n):**
```python
from pdf2image import convert_from_bytes
# ... complex code ...
```

**After (HTTP Request):**
```
POST https://your-app.railway.app/convert-pdf
{
  "pdf_url": "{{ $json.link }}?pdf=3103",
  "dpi": 200,
  "width": 1080,
  "height": 1080,
  "format": "jpg",
  "quality": 90,
  "crop_mode": "smart_crop"
}
```

## 🎯 Example n8n Workflows

### Workflow 1: Generate Carousel from Post Content

```
Manual Trigger
    ↓
Get Post Data (title, content, featured_image_url, pdf_url)
    ↓
HTTP Request → POST /generate-carousel
    ↓
Code → Convert base64 to binary
    ↓
LinkedIn Upload (Carousel)
```

### Workflow 2: Convert PDF to Images (Legacy)

```
Manual Trigger
    ↓
Set PDF URL
    ↓
HTTP Request → POST /convert-pdf
    ↓
Code → Convert base64 to binary
    ↓
LinkedIn Upload
```

## ⚙️ Configuration

### DPI (Image Quality)
- `100-150`: Low quality, small files (good for previews)
- `200`: Default, balanced quality/size
- `300+`: High quality, large files (print quality)

### Width/Height (Resizing)
- Set `width` to resize to specific pixel width (maintains aspect ratio)
- Set `height` to resize to specific pixel height (maintains aspect ratio)
- Set both for exact dimensions (uses `crop_mode` to handle aspect ratio differences)
- **LinkedIn Carousel optimal:** `width: 1080, height: 1080, crop_mode: "smart_crop"` (square format)
- **LinkedIn Carousel vertical:** `width: 1080, height: 1350, crop_mode: "smart_crop"`

### Crop Mode (Aspect Ratio Handling)
- **`"fit"`** (default): Maintains original aspect ratio, fits within dimensions. May add white padding if ratios don't match.
- **`"smart_crop"`** ⭐ **Best for LinkedIn!**: 
  - First page: Crops from top (shows title/header area)
  - Other pages: Center crop
  - Perfect for ensuring the first page title is visible in LinkedIn preview
- **`"crop"`**: Center crop for all pages
- **`"center"`**: Same as crop, center crop for all pages
- **`"top"`**: Always prefer top area (useful for documents with consistent headers)

### Format
- `"png"`: Lossless, larger files, supports transparency
- `"jpg"`: Compressed, smaller files, no transparency (better for LinkedIn)

### Quality (JPG only)
- `70-80`: Smaller files, slight quality loss
- `85-90`: Default, good balance (recommended for LinkedIn)
- `95-100`: High quality, larger files

### Examples:

**LinkedIn Carousel (optimized - square format):**
```json
{
  "pdf_url": "https://arturmarkus.com/post?pdf=3103",
  "dpi": 200,
  "width": 1080,
  "height": 1080,
  "format": "jpg",
  "quality": 90,
  "crop_mode": "smart_crop"
}
```

**LinkedIn Carousel (optimized - vertical format):**
```json
{
  "pdf_url": "https://arturmarkus.com/post?pdf=3103",
  "dpi": 200,
  "width": 1080,
  "height": 1350,
  "format": "jpg",
  "quality": 90,
  "crop_mode": "smart_crop"
}
```

**High Quality PNG:**
```json
{
  "pdf_url": "https://arturmarkus.com/post?pdf=3103",
  "dpi": 300,
  "format": "png"
}
```

**Small Preview:**
```json
{
  "pdf_url": "https://arturmarkus.com/post?pdf=3103",
  "dpi": 150,
  "width": 800,
  "format": "jpg",
  "quality": 80
}
```

## 🐛 Troubleshooting

### PDF Download Fails
- Check if PDF URL is publicly accessible
- Verify URL returns actual PDF (not HTML page)

### Images Too Large
- Reduce `dpi` parameter (try 150 or 100)
- Use `format: "jpg"` instead of PNG (much smaller files)
- Lower `quality` for JPG (try 80 instead of 90)
- Set `width` to limit image dimensions (e.g., `width: 1080`)

### Timeout
- Large PDFs may take time
- Increase n8n HTTP Request timeout to 60s+

## 📝 Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Run locally
python main.py

# Test endpoint
curl -X POST http://localhost:8000/convert-pdf \
  -H "Content-Type: application/json" \
  -d '{"pdf_url": "https://example.com/test.pdf"}'
```

## 🔐 Security Notes

- No authentication required (add if needed for production)
- CORS enabled for all origins (customize as needed)
- Rate limiting not implemented (add nginx/Railway proxy if needed)

## 📦 Tech Stack

- **FastAPI**: Modern Python web framework
- **pdf2image**: PDF to image conversion
- **Pillow**: Image processing
- **poppler-utils**: PDF rendering engine

## 🎨 Carousel Generation Features

- **AI-Powered Content Distribution**: LLM analyzes post content and creates optimal slide structure (3-7 slides)
- **Template System**: 
  - Slide 1: Featured image + title (eye-catching first impression)
  - Slides 2-N-1: Content slides with key points (not overloaded, creates curiosity)
  - Slide N: CTA with QR code to PDF (direct link to full content)
- **Brand Consistency**: Logo and "ARTUR MARKUS" branding on every slide
- **Page Numbering**: Bottom left on all slides (e.g., "1/5")
- **Optimized for LinkedIn**: 1080x1080px square format, JPG compression

## 🎉 That's it!

Your n8n workflows can now:
- Generate swipeable LinkedIn carousel posts from blog content
- Convert PDFs to images without local Python dependencies
