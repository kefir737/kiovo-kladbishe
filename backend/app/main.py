from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.orm import Session
from typing import List, Optional
import json
import os
import shutil
from pathlib import Path
from datetime import timedelta

from app.database import SessionLocal, engine, ContentBlock, SiteSettings, GalleryImage, AdminUser, init_db
from app.schemas import (
    ContentBlockCreate, ContentBlockUpdate, ContentBlockResponse,
    GalleryImageResponse, AllContentResponse
)
from app.auth import (
    verify_password, get_password_hash, create_access_token,
    get_current_user, ACCESS_TOKEN_EXPIRE_MINUTES, security
)

app = FastAPI(title="Kiovo Cemetery CMS")

# Инициализация БД при старте
init_db()

# Создаём директорию для загрузок
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", "/app/uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Монтируем статику для загруженных файлов
app.mount("/uploads/", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


# Dependency для получения сессии БД
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============== API Аутентификация ==============

@app.post("/api/login")
def login(username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    """Вход для администратора"""
    user = db.query(AdminUser).filter(AdminUser.username == username).first()
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Неверное имя пользователя или пароль")
    
    access_token = create_access_token(
        data={"sub": user.username},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    return {"access_token": access_token, "token_type": "bearer"}


@app.post("/api/change-password")
def change_password(
    old_password: str = Form(...),
    new_password: str = Form(...),
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Смена пароля"""
    # Получаем пользователя из текущей сессии
    user = db.query(AdminUser).filter(AdminUser.id == current_user.id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    
    if not verify_password(old_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Неверный текущий пароль")

    user.hashed_password = get_password_hash(new_password)
    db.commit()
    db.refresh(user)
    return {"message": "Пароль изменён"}


# ============== API для контента ==============

@app.get("/api/content")
def get_all_content(db: Session = Depends(get_db)):
    """Получить весь контент для фронтенда"""
    content = {}

    # Получаем текстовые блоки
    blocks = db.query(ContentBlock).all()
    for block in blocks:
        # Возвращаем и {key}, и {key}_content для совместимости
        content[block.key] = block.content
        content[f"{block.key}_content"] = block.content
        if block.title:
            content[f"{block.key}_title"] = block.title
        if block.extra_data:
            # Парсим JSON и добавляем поля напрямую
            try:
                extra = json.loads(block.extra_data)
                for k, v in extra.items():
                    if k in ('items', 'facilities'):
                        normalized = v
                        if isinstance(v, str):
                            try:
                                maybe_json = json.loads(v)
                                if isinstance(maybe_json, list):
                                    normalized = maybe_json
                            except json.JSONDecodeError:
                                normalized = v
                        content[f"{block.key}_{k}"] = json.dumps(normalized, ensure_ascii=False)
                    else:
                        content[f"{block.key}_{k}"] = v
            except:
                pass

    # Получаем изображения галереи - как чистый список dict
    images = db.query(GalleryImage).filter(
        GalleryImage.is_active == True
    ).order_by(GalleryImage.order).all()
    content["gallery_images"] = [
        {
            "id": img.id,
            "filename": img.filename,
            "title": img.title or "",
            "alt": img.alt or "",
            "order": img.order,
        }
        for img in images
    ]

    # Добавляем SEO настройки
    for setting in db.query(SiteSettings).all():
        content[setting.key] = setting.value

    return content


@app.get("/api/content/{key}")
def get_content_block(key: str, db: Session = Depends(get_db)):
    """Получить конкретный блок контента"""
    block = db.query(ContentBlock).filter(ContentBlock.key == key).first()
    if not block:
        raise HTTPException(status_code=404, detail="Block not found")
    return {
        "id": block.id,
        "key": block.key,
        "title": block.title,
        "content": block.content,
        "extra_data": block.extra_data
    }


@app.put("/api/content")
def update_content(
    title: Optional[str] = Form(None),
    content: Optional[str] = Form(None),
    address: Optional[str] = Form(None),
    coords: Optional[str] = Form(None),
    car: Optional[str] = Form(None),
    transport: Optional[str] = Form(None),
    summer: Optional[str] = Form(None),
    winter: Optional[str] = Form(None),
    rules: Optional[str] = Form(None),
    org: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    weekday: Optional[str] = Form(None),
    saturday: Optional[str] = Form(None),
    sunday: Optional[str] = Form(None),
    items: Optional[str] = Form(None),
    seo_title: Optional[str] = Form(None),
    seo_description: Optional[str] = Form(None),
    seo_keywords: Optional[str] = Form(None),
    favicon: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Обновить контент или SEO настройки"""
    
    # Если есть SEO поля — обновляем SiteSettings
    seo_fields = {
        'seo_title': seo_title,
        'seo_description': seo_description,
        'seo_keywords': seo_keywords,
        'favicon': favicon
    }
    has_seo = any(v is not None and v.strip() for v in seo_fields.values() if isinstance(v, str))
    
    if has_seo:
        for setting_key, value in seo_fields.items():
            if value is not None:
                setting = db.query(SiteSettings).filter(SiteSettings.key == setting_key).first()
                if not setting:
                    setting = SiteSettings(key=setting_key, value=value)
                    db.add(setting)
                else:
                    setting.value = value
    
    # Если есть title или content — обновляем ContentBlock
    # Определяем key из заголовка или используем default
    # Для обратной совместимости поддерживаем и /api/content/{key}
    
    db.commit()
    return {"status": "ok"}


@app.put("/api/content/{key}")
def update_content_block(
    key: str,
    title: Optional[str] = Form(None),
    content: Optional[str] = Form(None),
    address: Optional[str] = Form(None),
    coords: Optional[str] = Form(None),
    car: Optional[str] = Form(None),
    transport: Optional[str] = Form(None),
    summer: Optional[str] = Form(None),
    winter: Optional[str] = Form(None),
    rules: Optional[str] = Form(None),
    org: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    weekday: Optional[str] = Form(None),
    saturday: Optional[str] = Form(None),
    sunday: Optional[str] = Form(None),
    items: Optional[str] = Form(None),
    facilities: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Обновить блок контента"""
    block = db.query(ContentBlock).filter(ContentBlock.key == key).first()
    if not block:
        block = ContentBlock(key=key)
        db.add(block)

    if title is not None:
        block.title = title
    if content is not None:
        block.content = content

    # Собираем extra_data и не затираем существующие поля
    extra = {}
    if block.extra_data:
        try:
            parsed_extra = json.loads(block.extra_data)
            if isinstance(parsed_extra, dict):
                extra = parsed_extra
        except json.JSONDecodeError:
            extra = {}

    for field_name, value in [
        ("address", address), ("coords", coords), ("car", car), ("transport", transport),
        ("summer", summer), ("winter", winter), ("rules", rules),
        ("org", org), ("phone", phone),
        ("weekday", weekday), ("saturday", saturday), ("sunday", sunday),
        ("items", items), ("facilities", facilities)
    ]:
        if value is not None and value.strip():
            extra[field_name] = value

    if extra:
        block.extra_data = json.dumps(extra, ensure_ascii=False)

    db.commit()
    db.refresh(block)
    return block


# ============== API для галереи ==============

@app.post("/api/gallery/upload")
def upload_gallery_image(
    file: UploadFile = File(...),
    title: str = Form(""),
    alt: str = Form(""),
    order: int = Form(0),
    db: Session = Depends(get_db)
):
    """Загрузить изображение в галерею"""
    import re
    import unicodedata
    
    original_name = file.filename or "image.jpg"
    
    # Транслитерация кириллицы в латиницу
    def transliterate(text):
        cyrillic_to_latin = {
            'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'yo', 'ж': 'zh',
            'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o',
            'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'h', 'ц': 'ts',
            'ч': 'ch', 'ш': 'sh', 'щ': 'sch', 'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu',
            'я': 'ya',
            'А': 'A', 'Б': 'B', 'В': 'V', 'Г': 'G', 'Д': 'D', 'Е': 'E', 'Ё': 'Yo', 'Ж': 'Zh',
            'З': 'Z', 'И': 'I', 'Й': 'Y', 'К': 'K', 'Л': 'L', 'М': 'M', 'Н': 'N', 'О': 'O',
            'П': 'P', 'Р': 'R', 'С': 'S', 'Т': 'T', 'У': 'U', 'Ф': 'F', 'Х': 'H', 'Ц': 'Ts',
            'Ч': 'Ch', 'Ш': 'Sh', 'Щ': 'Sch', 'Ъ': '', 'Ы': 'Y', 'Ь': '', 'Э': 'E', 'Ю': 'Yu',
            'Я': 'Ya'
        }
        return ''.join(cyrillic_to_latin.get(c, c) for c in text)
    
    # Разделяем имя и расширение
    name_parts = original_name.rsplit('.', 1)
    if len(name_parts) == 2:
        name, ext = name_parts
        ext = ext.lower()
    else:
        name = original_name
        ext = 'jpg'
    
    # Транслитерируем и заменяем спецсимволы
    safe_name = transliterate(name)
    safe_name = re.sub(r'[^a-zA-Z0-9._-]', '_', safe_name)
    filename = f"{safe_name}.{ext}"
    
    file_path = UPLOAD_DIR / filename

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    image = GalleryImage(title=title, alt=alt, filename=filename, order=order)
    db.add(image)
    db.commit()
    db.refresh(image)

    return {"id": image.id, "filename": filename, "url": f"/uploads/{filename}"}


@app.get("/api/gallery")
def get_gallery(db: Session = Depends(get_db)):
    """Получить все изображения галереи"""
    return db.query(GalleryImage).order_by(GalleryImage.order).all()


@app.delete("/api/gallery/{image_id}")
def delete_gallery_image(image_id: int, db: Session = Depends(get_db)):
    """Удалить изображение из галереи"""
    image = db.query(GalleryImage).filter(GalleryImage.id == image_id).first()
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    
    file_path = UPLOAD_DIR / image.filename
    if file_path.exists():
        os.remove(file_path)
    
    db.delete(image)
    db.commit()
    
    return {"status": "deleted"}


@app.put("/api/gallery/{image_id}")
def update_gallery_image(
    image_id: int,
    title: Optional[str] = Form(None),
    alt: Optional[str] = Form(None),
    order: Optional[int] = Form(None),
    is_active: Optional[bool] = Form(None),
    db: Session = Depends(get_db)
):
    """Обновить данные изображения"""
    image = db.query(GalleryImage).filter(GalleryImage.id == image_id).first()
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    
    if title is not None:
        image.title = title
    if alt is not None:
        image.alt = alt
    if order is not None:
        image.order = order
    if is_active is not None:
        image.is_active = is_active
    
    db.commit()
    db.refresh(image)
    return image


@app.post("/api/upload-favicon")
def upload_favicon(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """Загрузить favicon"""
    file_extension = file.filename.split(".")[-1] if "." in file.filename else "svg"
    filename = f"favicon.{file_extension}"
    file_path = UPLOAD_DIR / filename
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # Сохраняем путь в БД
    setting = db.query(SiteSettings).filter(SiteSettings.key == "favicon").first()
    if not setting:
        setting = SiteSettings(key="favicon", value=f"/uploads/{filename}")
        db.add(setting)
    else:
        setting.value = f"/uploads/{filename}"
    db.commit()
    
    return {"filename": filename, "url": f"/uploads/{filename}"}


@app.post("/api/upload-infrastructure-svg")
def upload_infrastructure_svg(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """Загрузить SVG иконку для инфраструктуры"""
    del db  # endpoint does not persist metadata server-side

    if not file.filename.lower().endswith(".svg"):
        raise HTTPException(status_code=400, detail="Только SVG файлы разрешены")

    safe_stem = "".join(ch for ch in Path(file.filename).stem if ch.isalnum() or ch in ("-", "_")).strip("_")
    if not safe_stem:
        safe_stem = "infrastructure-icon"
    filename = f"{safe_stem}.svg"
    file_path = UPLOAD_DIR / filename

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    return {"filename": filename, "url": f"/uploads/{filename}"}


# ============== Админ-панель ==============
# Админка теперь на React, доступна через frontend

@app.get("/admin")
async def admin_panel():
    """Redirect to React admin panel"""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/")

