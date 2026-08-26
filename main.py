from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import asyncio
import os
import json
import logging
from typing import Optional

from models import VideoInfo, DownloadRequest, ProgressUpdate, ErrorResponse
from ws_manager import manager
from downloader import fetch_metadata, download_video, DOWNLOADS_DIR

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title='YT Downloader API', version='1.0.0')

# CORS: Read allowed origins from env var (comma-separated) or use localhost defaults
_default_origins = ['http://localhost:5173', 'http://localhost:3000', 'http://127.0.0.1:5173']
_env_origins = os.environ.get('ALLOWED_ORIGINS', '')
_origins = [o.strip() for o in _env_origins.split(',') if o.strip()] if _env_origins else _default_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
async def health_check():
    return {"status": "healthy"}

@app.get("/api/info", response_model=VideoInfo)
async def get_video_info(url: str = Query(..., min_length=1)):
    try:
        info = await fetch_metadata(url)
        return info
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error fetching info: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@app.get("/api/download/{filename}")
async def download_file(filename: str):
    file_path = os.path.join(DOWNLOADS_DIR, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
        
    return FileResponse(
        path=file_path,
        media_type='application/octet-stream',
        filename=filename,
        headers={"Content-Disposition": f"attachment; filename=\"{filename}\""}
    )

async def progress_callback(client_id: str, data: dict):
    await manager.send_json(client_id, data)

@app.websocket("/ws/progress/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str):
    await manager.connect(client_id, websocket)
    try:
        while True:
            data_str = await websocket.receive_text()
            try:
                data = json.loads(data_str)
                url = data.get('url')
                format_id = data.get('format_id')
                
                if url and format_id:
                    async def perform_download():
                        try:
                            filename = await download_video(url, format_id, client_id, progress_callback)
                            await manager.send_json(client_id, {
                                'status': 'finished',
                                'download_url': f'/api/download/{filename}'
                            })
                        except Exception as e:
                            logger.error(f"Download task failed: {e}")
                            
                    asyncio.create_task(perform_download())
                else:
                    await manager.send_json(client_id, {'status': 'error', 'error': 'Invalid download request, missing url or format_id'})
            except json.JSONDecodeError:
                await manager.send_json(client_id, {'status': 'error', 'error': 'Invalid JSON data'})
                
    except WebSocketDisconnect:
        manager.disconnect(client_id)
    except Exception as e:
        logger.error(f"WebSocket error for client {client_id}: {e}")
        manager.disconnect(client_id)

if __name__ == '__main__':
    import uvicorn
    uvicorn.run('main:app', host='0.0.0.0', port=8000, reload=True)
