from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl
import httpx
import io
import base64
from pdf2image import convert_from_bytes
from typing import List
import os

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
    dpi: int = 200  # Quality of images (higher = better quality but larger files)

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

@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "running",
        "service": "PDF to Images Helper",
        "version": "1.0.0",
        "endpoints": {
            "convert": "POST /convert-pdf",
            "health": "GET /health"
        }
    }

@app.get("/health")
async def health():
    """Health check for Railway"""
    return {"status": "healthy"}

@app.post("/convert-pdf", response_model=PDFConvertResponse)
async def convert_pdf(request: PDFConvertRequest):
    """
    Convert PDF from URL to images (PNG format)
    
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
            # Convert to PNG bytes
            img_byte_arr = io.BytesIO()
            image.save(img_byte_arr, format='PNG')
            img_bytes = img_byte_arr.getvalue()
            
            # Encode to base64
            img_base64 = base64.b64encode(img_bytes).decode('utf-8')
            
            results.append(ImageResult(
                page_number=idx + 1,
                image_base64=img_base64,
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

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
