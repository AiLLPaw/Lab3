import io
from fastapi.testclient import TestClient
from main import app
from PIL import Image

client = TestClient(app)


def test_read_root():
    """Проверка, что главная страница открывается."""
    response = client.get("/")
    assert response.status_code == 200
    assert "Шахматная заливка" in response.text


def test_process_checkerboard_success():
    """Тест успешной обработки изображения с нумерацией клеток."""
    # Создаём тестовое изображение в памяти (не требует файлов на диске)
    img = Image.new("RGB", (100, 100), color="red")
    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format="JPEG")
    img_byte_arr.seek(0)

    files = {"file": ("test.jpg", img_byte_arr, "image/jpeg")}
    data = {
        "cell_percent": "10",
        "r": "255",
        "g": "255",
        "b": "255",
        "resp": "test-token",   # непустой токен — проходит проверку капчи без ключа
        "show_numbers": "true", # включаем нумерацию клеток
    }

    response = client.post("/process_checkerboard", data=data, files=files)
    assert response.status_code == 200
    # Проверяем, что в ответе есть ссылки на сгенерированные картинки
    assert "orig_" in response.text
    assert "board_" in response.text
    assert "hist_orig_" in response.text
    assert "hist_board_" in response.text


def test_process_checkerboard_without_numbers():
    """Тест обработки без нумерации (галочка не отмечена)."""
    img = Image.new("RGB", (50, 50), color="blue")
    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format="PNG")
    img_byte_arr.seek(0)

    files = {"file": ("test.png", img_byte_arr, "image/png")}
    data = {
        "cell_percent": "25",
        "resp": "test-token",
        # show_numbers не передаём — имитируем неотмеченную галочку
    }

    response = client.post("/process_checkerboard", data=data, files=files)
    assert response.status_code == 200
    assert "board_" in response.text


def test_process_checkerboard_invalid_cell_percent():
    """Проверка валидации: размер клетки больше 100% должен давать 400."""
    img = Image.new("RGB", (10, 10), color="green")
    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format="JPEG")
    img_byte_arr.seek(0)

    files = {"file": ("bad.jpg", img_byte_arr, "image/jpeg")}
    data = {
        "cell_percent": "150",  # недопустимое значение
        "resp": "test-token",
    }

    response = client.post("/process_checkerboard", data=data, files=files)
    assert response.status_code == 400
    assert "диапазоне" in response.text or "400" in str(response.status_code)