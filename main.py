import io
import os
import hashlib
import shutil
import math
from fastapi import FastAPI, Request, Form, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import requests
import uvicorn

app = FastAPI()

# Создаём папку static ДО монтирования
os.makedirs("static", exist_ok=True)

# Указываем папку с шаблонами и монтируем каталог static
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")

LAST_IMAGE_PATH = "static/last_upload.jpg"


def clear_static_dir():
    """Удаляет всё содержимое папки static, кроме служебных файлов."""
    static_dir = "static"
    if not os.path.isdir(static_dir):
        return
    for name in os.listdir(static_dir):
        if name in ("last_upload.jpg", "styles.css"):
            continue
        path = os.path.join(static_dir, name)
        try:
            if os.path.isfile(path) or os.path.islink(path):
                os.remove(path)
            elif os.path.isdir(path):
                shutil.rmtree(path)
        except Exception:
            pass


def make_checkerboard_image(
    image: Image.Image,
    cell_percent: float,
    fill_color=(255, 255, 255),
    show_numbers: bool = False,
) -> Image.Image:
    """Закрашивает части изображения в шахматном порядке.
    Размер клетки задаётся в процентах от меньшего/исходного размера изображения.
    Если show_numbers=True, нумерует клетки по порядку.
    """
    arr = np.array(image.convert("RGB"), dtype=np.uint8)
    h, w, _ = arr.shape

    # Размер клетки в пикселях по проценту от размера изображения
    base_size = min(h, w)
    cell_size = max(1, int(round(base_size * (cell_percent / 100.0))))

    # Координаты строк и столбцов в сетке клеток
    row_idx = np.arange(h) // cell_size
    col_idx = np.arange(w) // cell_size

    # Шахматная маска (True там, где сумма индексов клетки нечётная)
    checker_mask = ((row_idx[:, None] + col_idx[None, :]) % 2) == 1

    result_arr = arr.copy()
    result_arr[checker_mask] = fill_color

    result_img = Image.fromarray(result_arr, mode="RGB")

    # Если включена нумерация, рисуем цифры
    if show_numbers:
        draw = ImageDraw.Draw(result_img)
        try:
            font_size = max(10, int(cell_size * 0.6))
            font = ImageFont.truetype("arial.ttf", font_size)
        except IOError:
            font = ImageFont.load_default()

        rows = math.ceil(h / cell_size)
        cols = math.ceil(w / cell_size)

        # Контрастный цвет текста в зависимости от яркости заливки
        brightness = (fill_color[0] * 299 + fill_color[1] * 587 + fill_color[2] * 114) / 1000
        text_color = (0, 0, 0) if brightness > 128 else (255, 255, 255)

        counter = 1
        for r in range(rows):
            for c in range(cols):
                center_x = c * cell_size + cell_size // 2
                center_y = r * cell_size + cell_size // 2

                text = str(counter)
                try:
                    bbox = draw.textbbox((0, 0), text, font=font)
                    text_w = bbox[2] - bbox[0]
                    text_h = bbox[3] - bbox[1]
                except AttributeError:
                    text_w, text_h = draw.textsize(text, font=font)

                draw.text(
                    (center_x - text_w // 2, center_y - text_h // 2),
                    text,
                    fill=text_color,
                    font=font,
                )
                counter += 1

    return result_img


def save_color_distribution(image: Image.Image, out_path: str, title: str) -> None:
    """Строит график распределения цветов (гистограмму каналов R, G, B) и сохраняет в файл."""
    arr = np.array(image.convert("RGB"))
    fig, ax = plt.subplots()
    ax.hist(arr[:, :, 0].ravel(), bins=32, range=(0, 256), color="red", alpha=0.5, label="R")
    ax.hist(arr[:, :, 1].ravel(), bins=32, range=(0, 256), color="green", alpha=0.5, label="G")
    ax.hist(arr[:, :, 2].ravel(), bins=32, range=(0, 256), color="blue", alpha=0.5, label="B")
    ax.set_title(title)
    ax.set_xlabel("Интенсивность канала")
    ax.set_ylabel("Число пикселей")
    ax.grid(True)
    ax.legend(loc="best")
    plt.tight_layout()
    plt.savefig(out_path)
    plt.close(fig)


def verify_recaptcha(resp_token: str, secret_key: str) -> bool:
    """Проверка Google reCAPTCHA."""
    if not secret_key or secret_key == "Your secret key":
        return bool(resp_token)
    payload = {
        "secret": secret_key,
        "response": resp_token,
    }
    response = requests.post("https://www.google.com/recaptcha/api/siteverify", data=payload)
    result = response.json()
    return bool(result.get("success"))


@app.get("/", response_class=HTMLResponse)
def read_root(request: Request):
    site_key = os.getenv("RECAPTCHA_SITE_KEY", "Your site key")
    return templates.TemplateResponse(request, "index.html", {"site_key": site_key})


@app.post("/process_checkerboard", response_class=HTMLResponse)
async def process_checkerboard(
    request: Request,
    cell_percent: float = Form(...),
    r: int = Form(255),
    g: int = Form(255),
    b: int = Form(255),
    resp: str = Form("0"),
    show_numbers: str = Form(None),
    file: UploadFile = File(None),
):
    secret_key = os.getenv("RECAPTCHA_SECRET_KEY", "Your secret key")
    if not verify_recaptcha(resp, secret_key):
        raise HTTPException(status_code=400, detail="Ошибка проверки капчи")

    if cell_percent <= 0 or cell_percent > 100:
        raise HTTPException(status_code=400, detail="Размер клетки должен быть в диапазоне (0, 100] процентов")

    # --- Определяем, откуда брать изображение ---
    if file is not None and file.filename:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Файл изображения пуст")
        with open(LAST_IMAGE_PATH, "wb") as f:
            f.write(content)
        source_bytes = content
        source_name = file.filename
    else:
        if not os.path.exists(LAST_IMAGE_PATH):
            raise HTTPException(
                status_code=400,
                detail="Нет файла: загрузите изображение (предыдущее не найдено)",
            )
        with open(LAST_IMAGE_PATH, "rb") as f:
            source_bytes = f.read()
        source_name = "last_upload.jpg"

    try:
        orig_img = Image.open(io.BytesIO(source_bytes)).convert("RGB")
    except Exception:
        raise HTTPException(status_code=400, detail="Не удалось открыть изображение")

    # Преобразуем строковое значение чекбокса в bool
    is_show_numbers = show_numbers is not None and show_numbers.lower() in ("true", "on", "1")

    board_img = make_checkerboard_image(
        orig_img,
        cell_percent=cell_percent,
        fill_color=(r, g, b),
        show_numbers=is_show_numbers,
    )

    # Очищаем static перед новой генерацией
    clear_static_dir()

    base_hash = hashlib.sha256((source_name or "image").encode("utf-8")).hexdigest()[:12]
    orig_name = f"orig_{base_hash}.jpg"
    board_name = f"board_{base_hash}.jpg"
    orig_hist_name = f"hist_orig_{base_hash}.png"
    board_hist_name = f"hist_board_{base_hash}.png"

    orig_img.save(os.path.join("static", orig_name), "JPEG")
    board_img.save(os.path.join("static", board_name), "JPEG")
    save_color_distribution(orig_img, os.path.join("static", orig_hist_name), "Распределение цветов (исходное)")
    save_color_distribution(board_img, os.path.join("static", board_hist_name), "Распределение цветов (шахматное)")

    return templates.TemplateResponse(
        request,
        "result.html",
        {
            "cell_percent": cell_percent,
            "orig_image": orig_name,
            "board_image": board_name,
            "orig_hist": orig_hist_name,
            "board_hist": board_hist_name,
            "show_numbers": is_show_numbers,
            "source_name": source_name,
        },
    )


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)