"""
VisionForge: AI-Powered Text-to-Image Generation Platform
With prompt optimization and creative image generation capabilities.
"""

import os
import json
import base64
import asyncio
import uuid
from datetime import datetime
from typing import Dict, List, Any, Optional, Literal
from dataclasses import dataclass, field
from enum import Enum
from contextlib import asynccontextmanager
from io import BytesIO

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel, Field
import uvicorn
import openai
import requests
from PIL import Image
from dotenv import load_dotenv
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, Float, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker
from prometheus_client import Counter, Histogram, Gauge, generate_latest
from fastapi.responses import Response

load_dotenv()

app = FastAPI(
    title="VisionForge",
    description="AI-Powered Text-to-Image Generation Platform",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///visionforge.db")
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

IMAGE_GENERATIONS = Counter('visionforge_generations_total', 'Total images generated', ['model', 'status'])
GENERATION_LATENCY = Histogram('visionforge_generation_latency_seconds', 'Generation latency')
ACTIVE_JOBS = Gauge('visionforge_active_jobs', 'Active generation jobs')
MODEL_USAGE = Counter('visionforge_model_usage_total', 'Model usage count', ['model'])


class ImageModel(str, Enum):
    DALL_E_3 = "dall-e-3"
    DALL_E_2 = "dall-e-2"
    STABLE_DIFFUSION_XL = "sdxl"
    MIDJOURNEY = "midjourney"


class ImageSize(str, Enum):
    SQUARE = "1024x1024"
    PORTRAIT = "1024x1792"
    LANDSCAPE = "1792x1024"
    HD_SQUARE = "1024x1024"
    HD_PORTRAIT = "1024x1792"
    HD_LANDSCAPE = "1792x1024"


class ImageQuality(str, Enum):
    STANDARD = "standard"
    HD = "hd"


class GenerationStyle(str, Enum):
    PHOTOREALISTIC = "photorealistic"
    ARTISTIC = "artistic"
    ANIME = "anime"
    ILLUSTRATION = "illustration"
    ARCHITECTURAL = "architectural"
    PRODUCT = "product"
    CONCEPT_ART = "concept_art"
    ABSTRACT = "abstract"


@dataclass
class GenerationJob:
    id: str
    prompt: str
    optimized_prompt: Optional[str] = None
    model: ImageModel = ImageModel.DALL_E_3
    size: ImageSize = ImageSize.SQUARE
    quality: ImageQuality = ImageQuality.STANDARD
    style: GenerationStyle = GenerationStyle.PHOTOREALISTIC
    n: int = 1
    seed: Optional[int] = None
    status: str = "pending"
    images: List[str] = field(default_factory=list)
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class GenerationRequest(BaseModel):
    prompt: str
    model: ImageModel = ImageModel.DALL_E_3
    size: ImageSize = ImageSize.SQUARE
    quality: ImageQuality = ImageQuality.STANDARD
    style: GenerationStyle = GenerationStyle.PHOTOREALISTIC
    n: int = Field(default=1, ge=1, le=4)
    seed: Optional[int] = None
    optimize_prompt: bool = True
    negative_prompt: Optional[str] = None


class PromptOptimizationRequest(BaseModel):
    prompt: str
    style: GenerationStyle = GenerationStyle.PHOTOREALISTIC
    model: ImageModel = ImageModel.DALL_E_3


class ImageVariationRequest(BaseModel):
    image_base64: str
    n: int = Field(default=1, ge=1, le=4)
    prompt: Optional[str] = None


class ImageEditRequest(BaseModel):
    image_base64: str
    mask_base64: str
    prompt: str
    n: int = Field(default=1, ge=1, le=4)


class GenerationJobResponse(BaseModel):
    job_id: str
    status: str
    images: List[str] = []
    error: Optional[str] = None


generation_jobs: Dict[str, GenerationJob] = {}


def get_openai_client():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    return openai.AsyncOpenAI(api_key=api_key)


STYLE_PROMPTS = {
    GenerationStyle.PHOTOREALISTIC: "photorealistic, highly detailed, 8k resolution, professional photography, natural lighting, sharp focus",
    GenerationStyle.ARTISTIC: "artistic, creative, expressive, museum quality, masterpiece, trending on artstation",
    GenerationStyle.ANIME: "anime style, manga, cel shaded, vibrant colors, detailed character design, studio ghibli style",
    GenerationStyle.ILLUSTRATION: "digital illustration, vector art, clean lines, flat design, modern illustration style",
    GenerationStyle.ARCHITECTURAL: "architectural visualization, photorealistic rendering, octane render, unreal engine 5, architectural photography",
    GenerationStyle.PRODUCT: "product photography, commercial photography, studio lighting, clean background, high end product shot",
    GenerationStyle.CONCEPT_ART: "concept art, game art, matte painting, detailed environment design, fantasy concept art",
    GenerationStyle.ABSTRACT: "abstract art, non-representational, geometric shapes, color theory, modern abstract expressionism",
}


async def optimize_prompt(prompt: str, style: GenerationStyle, model: ImageModel) -> str:
    client = get_openai_client()
    if not client:
        return prompt

    style_suffix = STYLE_PROMPTS.get(style, "")

    system_prompt = f"""You are an expert prompt engineer for AI image generation.
    Optimize the user's prompt for {model.value} to produce the best results.

    Guidelines:
    - Be specific and descriptive
    - Include lighting, composition, camera details if photographic
    - Include style, medium, technique if artistic
    - Add quality modifiers (8k, masterpiece, etc.)
    - Keep under 4000 characters for DALL-E 3
    - Style context: {style_suffix}

    Return ONLY the optimized prompt, no explanations."""

    user_prompt = f"Original prompt: {prompt}"

    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7,
            max_tokens=500
        )
        optimized = response.choices[0].message.content.strip()
        return optimized if optimized else prompt
    except Exception:
        return prompt


async def generate_dalle(job: GenerationJob) -> List[str]:
    client = get_openai_client()
    if not client:
        raise HTTPException(500, "OpenAI API not configured")

    MODEL_USAGE.labels(model=job.model.value).inc()

    size_map = {
        ImageSize.SQUARE: "1024x1024",
        ImageSize.PORTRAIT: "1024x1792",
        ImageSize.LANDSCAPE: "1792x1024",
        ImageSize.HD_SQUARE: "1024x1024",
        ImageSize.HD_PORTRAIT: "1024x1792",
        ImageSize.HD_LANDSCAPE: "1792x1024",
    }

    quality = job.quality.value if job.model == ImageModel.DALL_E_3 else "standard"

    images = []
    for i in range(job.n):
        try:
            response = await client.images.generate(
                model=job.model.value,
                prompt=job.optimized_prompt or job.prompt,
                size=size_map.get(job.size, "1024x1024"),
                quality=quality,
                n=1,
                response_format="b64_json"
            )
            images.append(response.data[0].b64_json)
        except Exception as e:
            raise HTTPException(500, f"Generation failed: {str(e)}")

    return images


async def generate_stable_diffusion(job: GenerationJob) -> List[str]:
    api_key = os.getenv("STABILITY_API_KEY")
    if not api_key:
        raise HTTPException(500, "Stability AI API not configured")

    MODEL_USAGE.labels(model=job.model.value).inc()

    url = "https://api.stability.ai/v2beta/stable-image/generate/sdxl"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "image/*"
    }

    images = []
    for i in range(job.n):
        data = {
            "prompt": job.optimized_prompt or job.prompt,
            "aspect_ratio": job.size.value.replace("x", ":"),
            "output_format": "png",
        }
        if job.negative_prompt:
            data["negative_prompt"] = job.negative_prompt
        if job.seed:
            data["seed"] = job.seed

        try:
            response = requests.post(url, headers=headers, files={"none": ""}, data=data)
            if response.status_code == 200:
                img_b64 = base64.b64encode(response.content).decode()
                images.append(img_b64)
            else:
                raise HTTPException(500, f"SDXL generation failed: {response.text}")
        except Exception as e:
            raise HTTPException(500, f"Generation failed: {str(e)}")

    return images


async def process_generation(job_id: str):
    job = generation_jobs.get(job_id)
    if not job:
        return

    ACTIVE_JOBS.inc()
    job.status = "processing"

    with GENERATION_LATENCY.time():
        try:
            if job.model in [ImageModel.DALL_E_3, ImageModel.DALL_E_2]:
                images = await generate_dalle(job)
            elif job.model == ImageModel.STABLE_DIFFUSION_XL:
                images = await generate_stable_diffusion(job)
            else:
                raise HTTPException(500, f"Model {job.model} not implemented")

            job.images = images
            job.status = "completed"
            job.completed_at = datetime.now()
            IMAGE_GENERATIONS.labels(model=job.model.value, status="success").inc()

        except Exception as e:
            job.status = "failed"
            job.error = str(e)
            job.completed_at = datetime.now()
            IMAGE_GENERATIONS.labels(model=job.model.value, status="error").inc()
        finally:
            ACTIVE_JOBS.dec()


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("VisionForge started")
    yield
    print("VisionForge stopped")


app = FastAPI(
    title="VisionForge",
    description="AI-Powered Text-to-Image Generation Platform",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {
        "name": "VisionForge",
        "version": "1.0.0",
        "description": "AI-Powered Text-to-Image Generation Platform",
        "models": [m.value for m in ImageModel],
        "styles": [s.value for s in GenerationStyle],
        "sizes": [s.value for s in ImageSize],
        "endpoints": {
            "generate": "/api/generate",
            "optimize": "/api/optimize-prompt",
            "variation": "/api/variation",
            "edit": "/api/edit",
            "job": "/api/jobs/{job_id}",
            "gallery": "/api/gallery"
        }
    }


@app.get("/metrics")
async def metrics():
    return Response(content=generate_latest(), media_type="text/plain")


@app.post("/api/generate", response_model=GenerationJobResponse)
async def generate(request: GenerationRequest, background_tasks: BackgroundTasks):
    job_id = str(uuid.uuid4())[:8]

    optimized_prompt = request.prompt
    if request.optimize_prompt:
        optimized_prompt = await optimize_prompt(request.prompt, request.style, request.model)

    job = GenerationJob(
        id=job_id,
        prompt=request.prompt,
        optimized_prompt=optimized_prompt,
        model=request.model,
        size=request.size,
        quality=request.quality,
        style=request.style,
        n=request.n,
        seed=request.seed,
        negative_prompt=request.negative_prompt
    )

    generation_jobs[job_id] = job
    background_tasks.add_task(process_generation, job_id)

    return GenerationJobResponse(
        job_id=job_id,
        status="pending"
    )


@app.get("/api/jobs/{job_id}", response_model=GenerationJobResponse)
async def get_job(job_id: str):
    job = generation_jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")

    return GenerationJobResponse(
        job_id=job.id,
        status=job.status,
        images=job.images,
        error=job.error
    )


@app.post("/api/optimize-prompt")
async def optimize_prompt_endpoint(request: PromptOptimizationRequest):
    optimized = await optimize_prompt(request.prompt, request.style, request.model)
    return {
        "original_prompt": request.prompt,
        "optimized_prompt": optimized,
        "style": request.style.value,
        "model": request.model.value
    }


@app.post("/api/variation")
async def create_variation(request: ImageVariationRequest):
    client = get_openai_client()
    if not client:
        raise HTTPException(500, "OpenAI API not configured")

    try:
        image_data = base64.b64decode(request.image_base64)
        image_file = BytesIO(image_data)

        response = await client.images.create_variation(
            image=image_file,
            n=request.n,
            size="1024x1024",
            response_format="b64_json"
        )

        images = [img.b64_json for img in response.data]
        return {"images": images, "count": len(images)}
    except Exception as e:
        raise HTTPException(500, f"Variation failed: {str(e)}")


@app.post("/api/edit")
async def edit_image(request: ImageEditRequest):
    client = get_openai_client()
    if not client:
        raise HTTPException(500, "OpenAI API not configured")

    try:
        image_data = base64.b64decode(request.image_base64)
        mask_data = base64.b64decode(request.mask_base64)

        image_file = BytesIO(image_data)
        mask_file = BytesIO(mask_data)

        response = await client.images.edit(
            image=image_file,
            mask=mask_file,
            prompt=request.prompt,
            n=request.n,
            size="1024x1024",
            response_format="b64_json"
        )

        images = [img.b64_json for img in response.data]
        return {"images": images, "count": len(images)}
    except Exception as e:
        raise HTTPException(500, f"Edit failed: {str(e)}")


@app.get("/api/gallery")
async def get_gallery(limit: int = 50, offset: int = 0):
    jobs = sorted(
        [j for j in generation_jobs.values() if j.status == "completed"],
        key=lambda x: x.created_at,
        reverse=True
    )

    paginated = jobs[offset:offset + limit]

    return {
        "images": [
            {
                "job_id": j.id,
                "prompt": j.prompt,
                "optimized_prompt": j.optimized_prompt,
                "model": j.model.value,
                "style": j.style.value,
                "images": j.images,
                "created_at": j.created_at.isoformat()
            }
            for j in paginated
        ],
        "total": len(jobs),
        "limit": limit,
        "offset": offset
    }


@app.delete("/api/gallery/{job_id}")
async def delete_from_gallery(job_id: str):
    if job_id not in generation_jobs:
        raise HTTPException(404, "Job not found")
    del generation_jobs[job_id]
    return {"message": "Deleted"}


@app.post("/api/upscale")
async def upscale_image(image_base64: str = Form(...), scale: int = Form(2)):
    try:
        image_data = base64.b64decode(image_base64)
        image = Image.open(BytesIO(image_data))

        new_size = (image.width * scale, image.height * scale)
        upscaled = image.resize(new_size, Image.Resampling.LANCZOS)

        buffer = BytesIO()
        upscaled.save(buffer, format="PNG")
        buffer.seek(0)

        upscaled_b64 = base64.b64encode(buffer.getvalue()).decode()
        return {"image": upscaled_b64, "original_size": image.size, "new_size": upscaled.size}
    except Exception as e:
        raise HTTPException(500, f"Upscale failed: {str(e)}")


@app.get("/api/dashboard/stats")
async def dashboard_stats():
    total = len(generation_jobs)
    completed = sum(1 for j in generation_jobs.values() if j.status == "completed")
    failed = sum(1 for j in generation_jobs.values() if j.status == "failed")
    pending = sum(1 for j in generation_jobs.values() if j.status in ["pending", "processing"])

    model_usage = {}
    for job in generation_jobs.values():
        model_usage[job.model.value] = model_usage.get(job.model.value, 0) + 1

    style_usage = {}
    for job in generation_jobs.values():
        style_usage[job.style.value] = style_usage.get(job.style.value, 0) + 1

    return {
        "total_generations": total,
        "completed": completed,
        "failed": failed,
        "pending": pending,
        "success_rate": completed / max(total, 1) * 100,
        "model_usage": model_usage,
        "style_usage": style_usage
    }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8005)
