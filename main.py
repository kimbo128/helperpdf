from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl, Field, field_validator
import httpx
import io
import base64
from pdf2image import convert_from_bytes
from PIL import Image, ImageDraw, ImageFont
from typing import List, Optional, Literal
import os
import qrcode
import textwrap

app = FastAPI(title="PDF to Images Helper for n8n")

# Enable CORS for n8n
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class PDFConvertRequest(BaseModel):
    pdf_url: str
    dpi: int = Field(default=200, ge=50, le=600, description="Quality of images (higher = better quality but larger files)")
    width: Optional[int] = Field(default=None, gt=0, le=10000, description="Target width in pixels (maintains aspect ratio if height not set)")
    height: Optional[int] = Field(default=None, gt=0, le=10000, description="Target height in pixels")
    format: str = Field(default="png", description="Output format: 'png' or 'jpg'")
    quality: int = Field(default=85, ge=1, le=100, description="JPEG quality (1-100, only used for JPG format)")
    crop_mode: Literal["fit", "crop", "smart_crop", "center", "top"] = Field(
        default="fit",
        description="How to handle aspect ratio mismatch: 'fit' (maintain ratio, may add padding), 'crop' (crop to fit, center), 'smart_crop' (crop top for first page, center for others), 'center' (center crop), 'top' (prefer top area)"
    )
    
    @field_validator('format')
    @classmethod
    def validate_format(cls, v):
        if v.lower() not in ['png', 'jpg', 'jpeg']:
            raise ValueError("format must be 'png', 'jpg', or 'jpeg'")
        return v.lower()

class ImageResult(BaseModel):
    page_number: int
    image_base64: str
    mime_type: str = "image/png"
    size_bytes: int

class PDFConvertResponse(BaseModel):
    success: bool
    total_pages: int
    images: List[ImageResult]
    message: str = ""

class CarouselGenerateRequest(BaseModel):
    title: str = Field(description="Post title")
    post_content: str = Field(description="Full post content (HTML or plain text)")
    pdf_url: str = Field(description="URL to the PDF file")
    featured_image_url: Optional[str] = Field(default=None, description="URL to the featured image/title image of the blog post")
    llm_api_url: Optional[str] = Field(default="https://coremind.up.railway.app/workflow/t4uHeQCGqEQTr9qr", description="URL to LLM API for content analysis")
    format: str = Field(default="jpg", description="Output format: 'png' or 'jpg'")
    quality: int = Field(default=90, ge=1, le=100, description="JPEG quality (1-100)")
    
    @field_validator('format')
    @classmethod
    def validate_format(cls, v):
        if v.lower() not in ['png', 'jpg', 'jpeg']:
            raise ValueError("format must be 'png', 'jpg', or 'jpeg'")
        return v.lower()

class CarouselSlide(BaseModel):
    slide_number: int
    slide_type: Literal["title", "content", "cta"]
    content: str = Field(description="Content/text for this slide")
    image_base64: str
    mime_type: str = "image/jpeg"
    size_bytes: int

class CarouselGenerateResponse(BaseModel):
    success: bool
    total_slides: int
    slides: List[CarouselSlide]
    message: str = ""

@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "running",
        "service": "PDF to Images Helper",
        "version": "2.0.0",
        "endpoints": {
            "convert": "POST /convert-pdf",
            "generate_carousel": "POST /generate-carousel",
            "health": "GET /health"
        }
    }

@app.get("/health")
async def health():
    """Health check for Railway"""
    return {"status": "healthy"}

def smart_crop_image(image: Image.Image, target_width: int, target_height: int, crop_mode: str, is_first_page: bool = False) -> Image.Image:
    """
    Intelligently crop/resize image to target dimensions based on crop_mode.
    
    Args:
        image: PIL Image to process
        target_width: Target width in pixels
        target_height: Target height in pixels
        crop_mode: How to handle aspect ratio ('fit', 'crop', 'smart_crop', 'center', 'top')
        is_first_page: Whether this is the first page (for smart_crop mode)
    
    Returns:
        Processed PIL Image
    """
    original_width, original_height = image.size
    target_aspect = target_width / target_height
    original_aspect = original_width / original_height
    
    if crop_mode == "fit":
        # Maintain aspect ratio, fit within dimensions (may add padding)
        if original_aspect > target_aspect:
            # Image is wider - fit to width
            scale = target_width / original_width
            new_width = target_width
            new_height = int(original_height * scale)
        else:
            # Image is taller - fit to height
            scale = target_height / original_height
            new_width = int(original_width * scale)
            new_height = target_height
        
        image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
        
        # Create new image with target size and white background
        result = Image.new('RGB', (target_width, target_height), (255, 255, 255))
        if image.mode == 'RGBA':
            result.paste(image, ((target_width - new_width) // 2, (target_height - new_height) // 2), image)
        else:
            result.paste(image, ((target_width - new_width) // 2, (target_height - new_height) // 2))
        return result
    
    elif crop_mode == "smart_crop":
        # For first page: prefer top area (where title/header usually is)
        # For other pages: center crop
        if is_first_page:
            crop_mode_actual = "top"
        else:
            crop_mode_actual = "center"
    else:
        crop_mode_actual = crop_mode
    
    # Calculate scale to cover target dimensions
    if original_aspect > target_aspect:
        # Image is wider - scale to height, crop width
        scale = target_height / original_height
    else:
        # Image is taller - scale to width, crop height
        scale = target_width / original_width
    
    # Resize to cover target area
    new_width = int(original_width * scale)
    new_height = int(original_height * scale)
    image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
    
    # Calculate crop position
    if crop_mode_actual == "top":
        # Prefer top area (for first page with title/header)
        left = (new_width - target_width) // 2
        top = 0  # Start from top
        right = left + target_width
        bottom = target_height
    elif crop_mode_actual == "center":
        # Center crop
        left = (new_width - target_width) // 2
        top = (new_height - target_height) // 2
        right = left + target_width
        bottom = top + target_height
    else:  # "crop" defaults to center
        left = (new_width - target_width) // 2
        top = (new_height - target_height) // 2
        right = left + target_width
        bottom = top + target_height
    
    # Crop the image
    return image.crop((left, top, right, bottom))


def create_qr_code(url: str, size: int = 200) -> Image.Image:
    """Create QR code image"""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white")
    # Resize to desired size
    qr_img = qr_img.resize((size, size), Image.Resampling.LANCZOS)
    return qr_img

def get_font(size: int, bold: bool = False):
    """Get font, fallback to default if not available"""
    try:
        if bold:
            # Try to load bold font
            try:
                return ImageFont.truetype("arialbd.ttf", size)
            except:
                try:
                    return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size)
                except:
                    pass
        else:
            try:
                return ImageFont.truetype("arial.ttf", size)
            except:
                try:
                    return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size)
                except:
                    pass
    except:
        pass
    # Fallback to default font
    return ImageFont.load_default()

def wrap_text(text: str, max_width: int, font) -> List[str]:
    """Wrap text to fit within max_width pixels"""
    words = text.split()
    lines = []
    current_line = []
    
    for word in words:
        test_line = ' '.join(current_line + [word])
        bbox = font.getbbox(test_line)
        width = bbox[2] - bbox[0]
        
        if width <= max_width:
            current_line.append(word)
        else:
            if current_line:
                lines.append(' '.join(current_line))
            current_line = [word]
    
    if current_line:
        lines.append(' '.join(current_line))
    
    return lines if lines else [text]

async def call_llm_for_slides(title: str, post_content: str, llm_api_url: str) -> dict:
    """Call LLM API to determine slide structure and content"""
    try:
        # Extract plain text from HTML if needed
        import re
        text_content = re.sub(r'<[^>]+>', '', post_content)
        text_content = text_content[:2000]  # Limit length
        
        prompt = f"""You are a content strategist creating a LinkedIn carousel post.

Post Title: {title}
Post Content (excerpt): {text_content[:1000]}...

Your task:
1. Determine the optimal number of slides (3-7 total)
2. Distribute content across slides to create interest and engagement
3. Keep each slide focused and not overloaded
4. Make content scannable and engaging

Return JSON in this exact format:
{{
  "total_slides": 5,
  "slides": [
    {{
      "slide_number": 1,
      "slide_type": "title",
      "content": "Title slide - just the title text"
    }},
    {{
      "slide_number": 2,
      "slide_type": "content",
      "content": "Key point 1 or hook - max 3-4 short bullet points or 1-2 sentences"
    }},
    {{
      "slide_number": 3,
      "slide_type": "content",
      "content": "Key point 2 - max 3-4 short bullet points or 1-2 sentences"
    }},
    {{
      "slide_number": 4,
      "slide_type": "content",
      "content": "Key point 3 or insight - max 3-4 short bullet points or 1-2 sentences"
    }},
    {{
      "slide_number": 5,
      "slide_type": "cta",
      "content": "Call to action text for last slide"
    }}
  ]
}}

Rules:
- Slide 1 is always type "title" with just the title
- Last slide is always type "cta"
- Middle slides are type "content"
- Keep content concise (max 50 words per slide)
- Use bullet points (•) or short sentences
- Make it engaging and create curiosity to read the full post"""

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                llm_api_url,
                json={"prompt": prompt},
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            result = response.json()
            
            # Try to extract JSON from response
            if isinstance(result, dict):
                return result
            elif isinstance(result, str):
                # Try to parse JSON from string
                import json
                # Look for JSON in the string
                json_match = re.search(r'\{.*\}', result, re.DOTALL)
                if json_match:
                    return json.loads(json_match.group())
            
            # Fallback: create default structure
            return create_default_slide_structure(title, post_content)
            
    except Exception as e:
        print(f"LLM call failed: {e}, using fallback")
        return create_default_slide_structure(title, post_content)

def create_title_slide(title: str, featured_image: Optional[Image.Image], slide_num: int, total_slides: int, width: int = 1080, height: int = 1080) -> Image.Image:
    """Create title slide (Template 1) with featured image and title"""
    # Create base image with white background
    img = Image.new('RGB', (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    
    # Logo area (top right) - simplified version
    logo_size = 60
    logo_x = width - logo_size - 40
    logo_y = 40
    
    # Draw logo square
    draw.rectangle([logo_x, logo_y, logo_x + logo_size, logo_y + logo_size], fill=(0, 0, 0))
    # Draw sun icon (simplified - circle with rays)
    sun_center = (logo_x + logo_size // 2, logo_y + logo_size // 3)
    sun_radius = 8
    draw.ellipse([sun_center[0] - sun_radius, sun_center[1] - sun_radius,
                  sun_center[0] + sun_radius, sun_center[1] + sun_radius], fill=(255, 255, 255))
    # Draw "AM" text
    font_small = get_font(12, bold=True)
    draw.text((logo_x + 5, logo_y + logo_size // 2), "AM", fill=(255, 255, 255), font=font_small)
    # Draw "ARTUR MARKUS" below logo
    font_tiny = get_font(10)
    draw.text((logo_x, logo_y + logo_size + 5), "ARTUR MARKUS", fill=(0, 0, 0), font=font_tiny)
    
    # Featured image area (center, taking up most of the space)
    if featured_image:
        img_width = width - 160
        img_height = height - 300
        featured_image_resized = featured_image.copy()
        featured_image_resized.thumbnail((img_width, img_height), Image.Resampling.LANCZOS)
        img_x = (width - featured_image_resized.width) // 2
        img_y = 120
        img.paste(featured_image_resized, (img_x, img_y))
        title_y = img_y + featured_image_resized.height + 30
    else:
        title_y = height // 2 - 50
    
    # Title text (centered, below image)
    font_title = get_font(48, bold=True)
    title_lines = wrap_text(title, width - 160, font_title)
    title_start_y = title_y
    line_height = 60
    for i, line in enumerate(title_lines):
        bbox = font_title.getbbox(line)
        text_width = bbox[2] - bbox[0]
        x = (width - text_width) // 2
        y = title_start_y + (i * line_height)
        draw.text((x, y), line, fill=(0, 0, 0), font=font_title)
    
    # "READ MORE" bottom left
    font_read = get_font(16, bold=True)
    draw.text((40, height - 80), "READ MORE", fill=(0, 0, 0), font=font_read)
    # Arrow circle
    arrow_x = 200
    arrow_y = height - 75
    draw.ellipse([arrow_x, arrow_y, arrow_x + 30, arrow_y + 30], outline=(0, 0, 0), width=2)
    # Arrow
    draw.polygon([(arrow_x + 10, arrow_y + 15), (arrow_x + 20, arrow_y + 15), (arrow_x + 15, arrow_y + 10)], fill=(0, 0, 0))
    draw.polygon([(arrow_x + 10, arrow_y + 15), (arrow_x + 20, arrow_y + 15), (arrow_x + 15, arrow_y + 20)], fill=(0, 0, 0))
    
    # Page number bottom left
    font_page = get_font(14)
    draw.text((40, height - 40), f"{slide_num}/{total_slides}", fill=(100, 100, 100), font=font_page)
    
    return img

def create_content_slide(content: str, slide_num: int, total_slides: int, width: int = 1080, height: int = 1080) -> Image.Image:
    """Create content slide (Template 2) with text content"""
    img = Image.new('RGB', (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    
    # Logo (same as title slide)
    logo_size = 60
    logo_x = width - logo_size - 40
    logo_y = 40
    draw.rectangle([logo_x, logo_y, logo_x + logo_size, logo_y + logo_size], fill=(0, 0, 0))
    sun_center = (logo_x + logo_size // 2, logo_y + logo_size // 3)
    sun_radius = 8
    draw.ellipse([sun_center[0] - sun_radius, sun_center[1] - sun_radius,
                  sun_center[0] + sun_radius, sun_center[1] + sun_radius], fill=(255, 255, 255))
    font_small = get_font(12, bold=True)
    draw.text((logo_x + 5, logo_y + logo_size // 2), "AM", fill=(255, 255, 255), font=font_small)
    font_tiny = get_font(10)
    draw.text((logo_x, logo_y + logo_size + 5), "ARTUR MARKUS", fill=(0, 0, 0), font=font_tiny)
    
    # Content area (centered)
    font_content = get_font(32)
    content_width = width - 200  # More space for bullet points
    line_height = 50
    
    # Check if content has bullet points
    has_bullets = '•' in content or '-' in content or content.strip().startswith('*')
    
    if has_bullets:
        # Split by bullet points
        lines = [line.strip() for line in content.split('\n') if line.strip()]
        bullet_lines = []
        for line in lines:
            # Remove bullet markers and wrap
            clean_line = line.lstrip('•-* ').strip()
            wrapped = wrap_text(clean_line, content_width - 60, font_content)  # -60 for bullet space
            bullet_lines.extend([('•', wrapped[0])] if wrapped else [])
            for wrapped_line in wrapped[1:]:
                bullet_lines.append((' ', wrapped_line))  # Indent continuation lines
        
        # Calculate total height
        total_height = len(bullet_lines) * line_height
        start_y = (height - total_height) // 2
        
        # Draw bullet points and text
        for i, (bullet, text) in enumerate(bullet_lines):
            y = start_y + (i * line_height)
            # Draw bullet
            if bullet == '•':
                draw.text((width // 2 - content_width // 2 + 20, y), bullet, fill=(0, 0, 0), font=font_content)
            # Draw text
            bbox = font_content.getbbox(text)
            text_width = bbox[2] - bbox[0]
            x = width // 2 - content_width // 2 + 60  # Start after bullet
            draw.text((x, y), text, fill=(0, 0, 0), font=font_content)
    else:
        # Regular text wrapping
        content_lines = wrap_text(content, content_width, font_content)
        total_content_height = len(content_lines) * line_height
        start_y = (height - total_content_height) // 2
        
        # Draw content lines
        for i, line in enumerate(content_lines):
            bbox = font_content.getbbox(line)
            text_width = bbox[2] - bbox[0]
            x = (width - text_width) // 2
            y = start_y + (i * line_height)
            draw.text((x, y), line, fill=(0, 0, 0), font=font_content)
    
    # Page number
    font_page = get_font(14)
    draw.text((40, height - 40), f"{slide_num}/{total_slides}", fill=(100, 100, 100), font=font_page)
    
    return img

def create_cta_slide(pdf_url: str, slide_num: int, total_slides: int, width: int = 1080, height: int = 1080) -> Image.Image:
    """Create CTA slide (Template 3) with share message and QR code"""
    img = Image.new('RGB', (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    
    # Logo (same as others)
    logo_size = 60
    logo_x = width - logo_size - 40
    logo_y = 40
    draw.rectangle([logo_x, logo_y, logo_x + logo_size, logo_y + logo_size], fill=(0, 0, 0))
    sun_center = (logo_x + logo_size // 2, logo_y + logo_size // 3)
    sun_radius = 8
    draw.ellipse([sun_center[0] - sun_radius, sun_center[1] - sun_radius,
                  sun_center[0] + sun_radius, sun_center[1] + sun_radius], fill=(255, 255, 255))
    font_small = get_font(12, bold=True)
    draw.text((logo_x + 5, logo_y + logo_size // 2), "AM", fill=(255, 255, 255), font=font_small)
    font_tiny = get_font(10)
    draw.text((logo_x, logo_y + logo_size + 5), "ARTUR MARKUS", fill=(0, 0, 0), font=font_tiny)
    
    # "SHARE THIS POST :)" bottom center
    font_cta = get_font(28, bold=True)
    cta_text = "SHARE THIS POST :)"
    bbox = font_cta.getbbox(cta_text)
    text_width = bbox[2] - bbox[0]
    cta_x = (width - text_width) // 2
    cta_y = height - 150
    draw.text((cta_x, cta_y), cta_text, fill=(0, 0, 0), font=font_cta)
    
    # QR Code (right side, centered vertically)
    qr_size = 200
    qr_img = create_qr_code(pdf_url, qr_size)
    qr_x = width - qr_size - 40
    qr_y = (height - qr_size) // 2
    img.paste(qr_img, (qr_x, qr_y))
    
    # Profile picture placeholder (bottom left) - will be added if available
    # For now, just a placeholder circle
    profile_size = 80
    profile_x = 40
    profile_y = height - profile_size - 40
    # Note: Actual profile picture should be loaded and pasted here
    
    # Page number
    font_page = get_font(14)
    draw.text((40, height - 40), f"{slide_num}/{total_slides}", fill=(100, 100, 100), font=font_page)
    
    return img

def create_default_slide_structure(title: str, post_content: str) -> dict:
    """Create default slide structure if LLM fails"""
    import re
    # Extract key points from content
    text = re.sub(r'<[^>]+>', '', post_content)
    sentences = [s.strip() for s in text.split('.') if len(s.strip()) > 20][:3]
    
    slides = [
        {"slide_number": 1, "slide_type": "title", "content": title}
    ]
    
    # Add content slides
    for i, sentence in enumerate(sentences[:3], start=2):
        slides.append({
            "slide_number": i,
            "slide_type": "content",
            "content": sentence[:100] + ("..." if len(sentence) > 100 else "")
        })
    
    # Add CTA slide
    slides.append({
        "slide_number": len(slides) + 1,
        "slide_type": "cta",
        "content": "Read the full post to discover more insights"
    })
    
    return {
        "total_slides": len(slides),
        "slides": slides
    }

@app.post("/convert-pdf", response_model=PDFConvertResponse)
async def convert_pdf(request: PDFConvertRequest):
    """
    Convert PDF from URL to images (PNG or JPG format)
    
    Supports optional resizing and format selection for optimized output.
    Returns array of base64-encoded images that can be used directly in n8n
    """
    try:
        # Download PDF
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(request.pdf_url, follow_redirects=True)
            response.raise_for_status()
            pdf_bytes = response.content
        
        # Convert PDF to images
        images = convert_from_bytes(pdf_bytes, dpi=request.dpi)
        
        # Convert each image to base64
        results = []
        for idx, image in enumerate(images):
            is_first_page = (idx == 0)
            
            # Resize/crop if width/height specified
            if request.width or request.height:
                original_width, original_height = image.size
                
                # Calculate target dimensions
                if request.width and request.height:
                    # Both specified: use exact dimensions with crop_mode
                    target_width = request.width
                    target_height = request.height
                    
                    # Apply smart cropping if crop_mode is not 'fit'
                    if request.crop_mode != "fit":
                        image = smart_crop_image(image, target_width, target_height, request.crop_mode, is_first_page)
                    else:
                        # Fit mode: maintain aspect ratio, may add padding
                        image = smart_crop_image(image, target_width, target_height, "fit", is_first_page)
                elif request.width:
                    # Only width: maintain aspect ratio
                    aspect_ratio = original_height / original_width
                    target_width = request.width
                    target_height = int(request.width * aspect_ratio)
                    image = image.resize((target_width, target_height), Image.Resampling.LANCZOS)
                else:
                    # Only height: maintain aspect ratio
                    aspect_ratio = original_width / original_height
                    target_height = request.height
                    target_width = int(request.height * aspect_ratio)
                    image = image.resize((target_width, target_height), Image.Resampling.LANCZOS)
            
            # Determine output format
            output_format = request.format.upper()
            if output_format not in ['PNG', 'JPG', 'JPEG']:
                output_format = 'PNG'
            
            # Convert to bytes
            img_byte_arr = io.BytesIO()
            
            if output_format == 'JPG' or output_format == 'JPEG':
                # Convert RGBA to RGB for JPEG (JPEG doesn't support transparency)
                if image.mode == 'RGBA':
                    rgb_image = Image.new('RGB', image.size, (255, 255, 255))
                    rgb_image.paste(image, mask=image.split()[3])  # Use alpha channel as mask
                    image = rgb_image
                elif image.mode != 'RGB':
                    image = image.convert('RGB')
                
                # Save as JPEG with quality setting
                image.save(img_byte_arr, format='JPEG', quality=request.quality, optimize=True)
                mime_type = 'image/jpeg'
            else:
                # Save as PNG
                image.save(img_byte_arr, format='PNG', optimize=True)
                mime_type = 'image/png'
            
            img_bytes = img_byte_arr.getvalue()
            
            # Encode to base64
            img_base64 = base64.b64encode(img_bytes).decode('utf-8')
            
            results.append(ImageResult(
                page_number=idx + 1,
                image_base64=img_base64,
                mime_type=mime_type,
                size_bytes=len(img_bytes)
            ))
        
        return PDFConvertResponse(
            success=True,
            total_pages=len(results),
            images=results,
            message=f"Successfully converted {len(results)} pages to images"
        )
        
    except httpx.HTTPError as e:
        raise HTTPException(
            status_code=400, 
            detail=f"Failed to download PDF: {str(e)}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to convert PDF: {str(e)}"
        )

@app.post("/generate-carousel", response_model=CarouselGenerateResponse)
async def generate_carousel(request: CarouselGenerateRequest):
    """
    Generate LinkedIn carousel slides from post content.
    
    Creates swipeable carousel images with:
    - Slide 1: Featured image + title
    - Slides 2-N-1: Content slides with key points
    - Slide N: CTA with QR code to PDF
    """
    try:
        # Load featured image if provided
        featured_image = None
        if request.featured_image_url:
            featured_image = await load_image_from_url_async(request.featured_image_url)
        
        # Call LLM to determine slide structure
        slide_structure = await call_llm_for_slides(
            request.title,
            request.post_content,
            request.llm_api_url
        )
        
        # Ensure we have valid structure
        total_slides = min(max(slide_structure.get("total_slides", 5), 3), 7)
        slides_data = slide_structure.get("slides", [])
        
        # Generate slides
        generated_slides = []
        for slide_data in slides_data[:total_slides]:
            slide_num = slide_data.get("slide_number", len(generated_slides) + 1)
            slide_type = slide_data.get("slide_type", "content")
            content = slide_data.get("content", "")
            
            if slide_type == "title":
                slide_img = create_title_slide(
                    request.title,
                    featured_image,
                    slide_num,
                    total_slides
                )
            elif slide_type == "cta":
                slide_img = create_cta_slide(
                    request.pdf_url,
                    slide_num,
                    total_slides
                )
            else:  # content
                slide_img = create_content_slide(
                    content,
                    slide_num,
                    total_slides
                )
            
            # Convert to bytes
            img_byte_arr = io.BytesIO()
            output_format = request.format.upper()
            
            if output_format == 'JPG' or output_format == 'JPEG':
                if slide_img.mode != 'RGB':
                    slide_img = slide_img.convert('RGB')
                slide_img.save(img_byte_arr, format='JPEG', quality=request.quality, optimize=True)
                mime_type = 'image/jpeg'
            else:
                slide_img.save(img_byte_arr, format='PNG', optimize=True)
                mime_type = 'image/png'
            
            img_bytes = img_byte_arr.getvalue()
            img_base64 = base64.b64encode(img_bytes).decode('utf-8')
            
            generated_slides.append(CarouselSlide(
                slide_number=slide_num,
                slide_type=slide_type,
                content=content,
                image_base64=img_base64,
                mime_type=mime_type,
                size_bytes=len(img_bytes)
            ))
        
        return CarouselGenerateResponse(
            success=True,
            total_slides=len(generated_slides),
            slides=generated_slides,
            message=f"Successfully generated {len(generated_slides)} carousel slides"
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate carousel: {str(e)}"
        )

async def load_image_from_url_async(url: str) -> Optional[Image.Image]:
    """Load image from URL asynchronously"""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, follow_redirects=True)
            response.raise_for_status()
            return Image.open(io.BytesIO(response.content))
    except Exception as e:
        print(f"Failed to load image from URL: {e}")
        return None

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
