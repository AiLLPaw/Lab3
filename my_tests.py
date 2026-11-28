# test_main.py
import io
from fastapi.testclient import TestClient
from main import app
from PIL import Image

client = TestClient(app)


def test_read_root():
    """Проверка, что главная страница открывается."""
    response = client.get("/")
    assert response.status_code == 200


def test_process_checkerboard_success():
    """Тест успешной обработки изображения."""
    # Создаем тестовое изображение в памяти
    img = Image.new('RGB', (100, 100), color='red')
    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format='JPEG')
    img_byte_arr.seek(0)

    # Отправляем POST-запрос
    # Примечание: Поле resp="0" может не пройти проверку капчи,
    # если у вас не настроено исключение для тестов.
    files = {'file': ('test.jpg', img_byte_arr, 'image/jpeg')}
    data = {
        'cell_percent': '10',
        'r': '255', 'g': '255', 'b': '255',
        'resp': 'test-token',  # Замените на логику обхода капчи
        'show_numbers': 'true'
    }

    response = client.post("/process_checkerboard", data=data, files=files)
    assert response.status_code == 200
    # Проверяем, что в ответе есть HTML (или ссылки на картинки)
    assert "orig_" in response.text


