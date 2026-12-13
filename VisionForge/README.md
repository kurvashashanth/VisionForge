# VisionForge 🎨

An AI-powered text-to-image generation platform with prompt optimization and creative image generation capabilities.

## Features

- **Multi-Model Support**: DALL-E 3, DALL-E 2, Stable Diffusion XL
- **Prompt Optimization**: GPT-4o powered automatic prompt enhancement
- **Style Presets**: 8 artistic styles (photorealistic, artistic, anime, illustration, architectural, product, concept art, abstract)
- **Image Variations**: Generate variations of existing images
- **Inpainting/Editing**: Edit specific regions with masks
- **Async Job Queue**: Background processing for high-quality generations
- **Gallery Management**: Browse, search, and manage generated images
- **Upscaling**: LANCZOS-based image upscaling
- **Prometheus Metrics**: Built-in monitoring

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Prompt    │────▶│  Prompt     │────▶│   Generation│
│   Input     │     │  Optimizer  │     │  (DALL-E/   │
│             │     │  (GPT-4o)   │     │   SDXL)     │
└─────────────┘     └─────────────┘     └─────────────┘
                                           │
                    ┌─────────────┐        │
                    │  Gallery &  │◀───────┤
                    │  Variations │        ▼
                    └─────────────┘  ┌─────────────┐
                                     │  Post-      │
                                     │  Processing │
                                     │ (Upscale,   │
                                     │  Edit, etc) │
                                     └─────────────┘
```

## Installation

```bash
git clone https://github.com/kurvashashanth/VisionForge.git
cd VisionForge

python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# Edit .env with your API keys
```

## Configuration

Create `.env` file:

```env
OPENAI_API_KEY=your_openai_key
STABILITY_API_KEY=your_stability_ai_key  # For SDXL
DATABASE_URL=sqlite:///visionforge.db
# Or PostgreSQL:
# DATABASE_URL=postgresql://user:pass@localhost/visionforge
```

## Usage

### Start the Server

```bash
python main.py
```

Server runs at `http://localhost:8005`

API Documentation: `http://localhost:8005/docs`

### API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Health check & capabilities |
| GET | `/metrics` | Prometheus metrics |
| POST | `/api/generate` | Generate images (async) |
| GET | `/api/jobs/{job_id}` | Check job status |
| POST | `/api/optimize-prompt` | Optimize prompt only |
| POST | `/api/variation` | Create image variations |
| POST | `/api/edit` | Inpainting/edit images |
| POST | `/api/upscale` | Upscale image |
| GET | `/api/gallery` | Browse generated images |
| DELETE | `/api/gallery/{job_id}` | Delete from gallery |
| GET | `/api/dashboard/stats` | Dashboard statistics |

### Example: Generate Images

```bash
curl -X POST http://localhost:8005/api/generate \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "A futuristic cityscape at sunset with flying cars",
    "model": "dall-e-3",
    "size": "1024x1024",
    "quality": "hd",
    "style": "concept_art",
    "n": 2,
    "optimize_prompt": true
  }'
```

Response:
```json
{
  "job_id": "a1b2c3d4",
  "status": "pending"
}
```

### Check Job Status

```bash
curl http://localhost:8005/api/jobs/a1b2c3d4
```

Response when completed:
```json
{
  "job_id": "a1b2c3d4",
  "status": "completed",
  "images": [
    "iVBORw0KGgoAAAANSUhEUgAA...",
    "iVBORw0KGgoAAAANSUhEUgAA..."
  ],
  "error": null
}
```

### Example: Optimize Prompt Only

```bash
curl -X POST http://localhost:8005/api/optimize-prompt \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "A cat sitting on a chair",
    "style": "photorealistic",
    "model": "dall-e-3"
  }'
```

Response:
```json
{
  "original_prompt": "A cat sitting on a chair",
  "optimized_prompt": "A fluffy tabby cat sitting elegantly on a vintage velvet armchair, golden hour lighting streaming through window, photorealistic, highly detailed, 8k resolution, professional photography, natural lighting, sharp focus, shallow depth of field",
  "style": "photorealistic",
  "model": "dall-e-3"
}
```

### Example: Create Variations

```bash
curl -X POST http://localhost:8005/api/variation \
  -H "Content-Type: application/json" \
  -d '{
    "image_base64": "iVBORw0KGgoAAAANSUhEUgAA...",
    "n": 3
  }'
```

### Example: Edit Image (Inpainting)

```bash
curl -X POST http://localhost:8005/api/edit \
  -H "Content-Type: application/json" \
  -d '{
    "image_base64": "iVBORw0KGgoAAAANSUhEUgAA...",
    "mask_base64": "iVBORw0KGgoAAAANSUhEUgAA...",
    "prompt": "A beautiful flower garden",
    "n": 2
  }'
```

### Example: Upscale Image

```bash
curl -X POST http://localhost:8005/api/upscale \
  -F "image_base64=iVBORw0KGgoAAAANSUhEUgAA..." \
  -F "scale=2"
```

### Browse Gallery

```bash
curl "http://localhost:8005/api/gallery?limit=20&offset=0"
```

### Dashboard Stats

```bash
curl http://localhost:8005/api/dashboard/stats
```

## Models

| Model | Quality | Speed | Cost | Best For |
|-------|---------|-------|------|----------|
| DALL-E 3 | Highest | Medium | High | Detailed, complex prompts |
| DALL-E 2 | High | Fast | Medium | General purpose |
| SDXL | High | Medium | Low* | Open source, customizable |

*Requires Stability AI API key

## Styles

| Style | Description | Best For |
|-------|-------------|----------|
| `photorealistic` | 8k, professional photography | Product shots, portraits, landscapes |
| `artistic` | Museum quality, expressive | Fine art, creative projects |
| `anime` | Manga, cel shaded, vibrant | Character design, illustrations |
| `illustration` | Vector art, clean lines | UI assets, icons, diagrams |
| `architectural` | Octane render, UE5 | Arch viz, interior design |
| `product` | Studio lighting, commercial | E-commerce, marketing |
| `concept_art` | Game art, matte painting | Game dev, world building |
| `abstract` | Geometric, non-representational | Backgrounds, patterns |

## Sizes

| Size | Aspect Ratio | Use Case |
|------|--------------|----------|
| `1024x1024` | 1:1 | Square, social media |
| `1024x1792` | 9:16 | Portrait, mobile |
| `1792x1024` | 16:9 | Landscape, desktop |

## Project Structure

```
VisionForge/
├── main.py              # FastAPI application
├── requirements.txt     # Dependencies
├── .env.example         # Environment template
├── visionforge.db       # SQLite database
└── README.md
```

## Deployment

### Docker

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["python", "main.py"]
```

```bash
docker build -t visionforge .
docker run -p 8005:8005 --env-file .env visionforge
```

### With Redis for Job Queue (Production)

```yaml
# docker-compose.yml
version: '3.8'
services:
  visionforge:
    build: .
    ports:
      - "8005:8005"
    environment:
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - STABILITY_API_KEY=${STABILITY_API_KEY}
      - REDIS_URL=redis://redis:6379
    depends_on:
      - redis
  redis:
    image: redis:7-alpine
```

## Monitoring

Prometheus metrics at `/metrics`:

- `visionforge_generations_total` - Generations by model/status
- `visionforge_generation_latency_seconds` - Latency histogram
- `visionforge_active_jobs` - Current processing jobs
- `visionforge_model_usage_total` - Model usage count

## Cost Optimization

- Use DALL-E 2 for drafts, DALL-E 3 for finals
- Batch generations with `n` parameter
- Cache optimized prompts
- Use SDXL for high-volume, cost-sensitive workloads

## Contributing

1. Fork the repository
2. Create feature branch
3. Add tests
4. Run linting
5. Submit PR

## License

MIT License

## Author

**Kurva Shashanth** - [GitHub](https://github.com/kurvashashanth)

---

*VisionForge: Forge your vision into reality.*