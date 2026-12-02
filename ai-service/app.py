"""Micro-service IA autonome (optionnel) : uvicorn app:app --port 8001"""
from typing import Optional
from fastapi import FastAPI, File, Form, UploadFile
from ai_service import classify_waste

app = FastAPI(title="Smart Manouba - AI service")

@app.post("/classify")
async def classify(image: Optional[UploadFile] = File(None), text: str = Form(""),
                   force_confidence: Optional[float] = Form(None), volume_hint: Optional[str] = Form(None)):
    data = await image.read() if image else None
    return classify_waste(data, text, image.filename if image else "", force_confidence, volume_hint)
