# Лабораторная работа № 4. Работа с отчётами

Индивидуальный вариант 4 — «Поставка заготовок». [Задание лабораторной работы](task.md) и [описание индивидуального варианта](../variant-4.md).

## 1. Системная диаграмма вариантов использования

![Системная диаграмма вариантов использования](diagrams/01-use-cases.png)

Рис. 1. Системная диаграмма вариантов использования ИС «Поставка заготовок»

Отчёты создаёт и просматривает администратор. Кладовщику доступны главное меню, приёмка поставки и выход. Права групп заданы в `app/data/access.json`. Каждый обработчик раздела отчётов использует `group_required`. [Карточка работы с запросами](../lab3/report.md#3-вариант-использования-работа-с-запросами) и [структуры данных приёмки](../lab3/report.md#22-структуры-данных-основного-бизнес-процесса) описаны в ЛР‑3.

## 2. Формулировки отчётов

| Отчёт | Формулировка |
| --- | --- |
| Поставленные заготовки за месяц | Для каждой пары «код заготовки, цена за штуку» показать наименование заготовки, суммарное количество и суммарную стоимость за месяц. |
| Поставки конкретного поставщика за месяц | Для выбранного поставщика показать код и наименование заготовки, цену за штуку, суммарное количество и суммарную стоимость за месяц по каждой паре «код заготовки, цена за штуку». При создании сохраняются агрегаты по всем поставщикам за выбранный месяц. |
| Поступление заготовок по материалам за месяц | Для каждого материала показать суммарное количество заготовок, суммарный вес в килограммах и суммарную стоимость за месяц. |

Период определяется датой поставки в накладной по московскому времени. В отчёт входят поставки с начала выбранного месяца до начала следующего. Стоимость каждой строки накладной — цена за штуку, умноженная на количество. Вес для отчёта по материалам считается как вес одной заготовки, умноженный на количество в строке.

## 3. Вариант использования «Работа с отчётами»

**Основной актор.** Администратор.

**Предусловие.** Администратор вошёл в систему.

**Гарантия успеха.** Пользователь получает подтверждение создания отчёта или видит ранее сохранённый результат за выбранный месяц.

### 3.1. Создание отчёта

1. Администратор нажимает «Работа с отчётами».
2. Система показывает меню с типами отчётов.
3. Администратор выбирает «Поставки конкретного поставщика за месяц».
4. Система показывает форму ввода года и месяца.
5. Администратор вводит год и месяц и нажимает «Создать».
6. Система сообщает, что отчёт создан, и сохраняет введённый период в форме.

**Альтернативы и исключения**

- 2а. Если сессия завершилась, система открывает форму входа. Для группы без права доступа открывается страница HTTP 403. Те же проверки выполняются при обращении к форме или отправке данных.
- 6а. Неверный или незавершённый период. Система показывает сообщение и оставляет введённые значения для исправления.
- 6б. Отчёт за этот месяц уже существует. Система сообщает об этом. Из формы можно перейти к просмотру.
- 6в. За месяц нет поставок. Система сообщает об этом. Позднее, когда появятся данные, создание можно повторить.
- 6г. База данных недоступна или операция завершилась ошибкой. Система показывает сообщение об ошибке и сохраняет поля формы для повторной попытки.

![Диаграмма последовательности создания отчёта](diagrams/02-create-report.png)

Рис. 2. Создание отчёта о поставках конкретного поставщика

`GET /reports/supplier` открывает форму ввода года и месяца. На этом шаге название отчёта берётся из каталога в конфигурации приложения. После отправки формы с действием «Создать» обработчик `POST /reports/supplier` вызывает хранимую процедуру.

### 3.2. Просмотр отчёта

1. Администратор нажимает «Работа с отчётами».
2. Система показывает меню с типами отчётов.
3. Администратор выбирает «Поставки конкретного поставщика за месяц».
4. Система показывает форму ввода года и месяца.
5. Администратор вводит год и месяц и нажимает «Просмотреть».
6. Система показывает поставщиков, вошедших в сохранённый отчёт за этот период.
7. Администратор выбирает поставщика и нажимает «Просмотреть».
8. Система показывает период, название поставщика, его код и таблицу отчёта.

**Альтернативы и исключения**

- 2а. Если сессия завершилась, система открывает форму входа. Группа без права доступа получает HTTP 403.
- 6а. Год или месяц введены неверно. Система показывает сообщение и оставляет форму открытой.
- 6б. Отчёт за период ещё не создан. Система показывает сообщение и оставляет форму открытой.
- 6в. Для отчёта по заготовкам или материалам система сразу показывает таблицу, и сценарий завершается на шаге 6.
- 6г. Если БД недоступна, система сообщает об ошибке и сохраняет введённый период.
- 8а. Значение поставщика отсутствует в списке. Система предлагает выбрать значение из списка за тот же период.
- 8б. Если БД недоступна, система возвращает форму периода с сообщением об ошибке.

![Диаграмма последовательности просмотра отчёта](diagrams/03-view-report.png)

Рис. 3. Просмотр отчёта о поставках конкретного поставщика

Чтение начинается после нажатия «Просмотреть». Первый `POST /reports/supplier` передаёт год и месяц, а модель получает список поставщиков из таблицы `monthly_supplier_report` через `supplier_options.sql`. Второй `POST /reports/supplier` дополнительно передаёт код поставщика. Модель сверяет его со списком за тот же период и выполняет `view_supplier.sql`, чтобы прочитать строки сохранённого отчёта.

### 3.3. Требования к шаблонам

| Шаблон | Отображаемые данные | Действия пользователя |
| --- | --- | --- |
| `main_menu.html` | Для администратора есть пункт «Работа с отчётами» | Открыть раздел отчётов |
| `report_menu.html` | Названия отчётов из управляющей структуры | Выбрать отчёт или вернуться в главное меню |
| `report_form.html` | Название отчёта, поля года и месяца, результат операции или ошибка | Создать, просмотреть, исправить период или вернуться к меню |
| `report_filter.html` | Название отчёта, период, список поставщиков или ошибка выбора | Выбрать поставщика, открыть таблицу, изменить период или вернуться к меню |
| `report_result.html` | Название отчёта, период, выбранный поставщик для второго отчёта, заголовки колонок и сохранённые строки | Выбрать другой период или вернуться к меню |

## 4. Управляющая структура

Обработчики `report_menu` и `report_handler` находятся в `app/reports_bp/route.py`. Они принимают HTTP-запрос, передают действие и значения формы в модель и выбирают шаблон ответа. `app/reports_bp/model_route.py` проверяет период, получает SQL из `SQLProvider`, вызывает процедуру или читает сохранённые данные и возвращает `ResultInfo`. SQL для процедуры и чтения хранится в `app/reports_bp/sql`.

Словарь в [`app/data/reports.json`](../../../app/data/reports.json) загружается в `app.config["reports"]`. Ключ словаря входит в URL и указывает, какое описание использовать. Меню строится по записям этого словаря, а таблица — по списку `columns`.

| Поле | Назначение |
| --- | --- |
| `title` | Название отчёта в меню, форме и результатах |
| `create_sql` | Имя файла с `CALL`. Получает год и месяц, возвращает статус процедуры |
| `view_sql` | Имя файла чтения сохранённых строк. Получает год и месяц и, если указан фильтр, выбранное значение |
| `columns` | Упорядоченный список пар «поле результата, подпись колонки» |
| `filter.label` | Подпись дополнительного поля просмотра |
| `filter.options_sql` | Имя файла, который по году и месяцу возвращает колонки `value` и `label` для вариантов выбора |

Чтобы добавить новый тип, нужно создать для него таблицу и процедуру, положить SQL-файлы вызова и чтения в `app/reports_bp/sql` и добавить запись в каталог. Если при просмотре нужен выбор значения, в запись включается описание фильтра.

## 5. Хранение отчётов

| Таблица | Первичный ключ | Остальные данные |
| --- | --- | --- |
| `monthly_workpiece_report` | Год, месяц, код заготовки, цена | Наименование заготовки, количество, стоимость |
| `monthly_supplier_report` | Год, месяц, код поставщика, код заготовки, цена | Название поставщика, наименование заготовки, количество, стоимость |
| `monthly_material_report` | Год, месяц, материал | Количество, общий вес, стоимость |

Год и месяц имеют тип `INTEGER`, количество — `BIGINT`, цена — `NUMERIC(12, 2)`, стоимость и вес — `NUMERIC`. Коды и подписи копируются в таблицу на момент создания отчёта. Просмотр использует сохранённые строки, поэтому последующие изменения исходных данных не меняют результат.

## 6. Хранимые процедуры

Каждая процедура проверяет год и месяц, блокирует свою отчётную таблицу на время проверки и записи и проверяет наличие строк за период. Блокировка позволяет двум одновременным вызовам последовательно проверить существование отчёта. Веб-приложение выполняет вызов в транзакции `DBContextManager`. После успешного вызова транзакция фиксируется, при ошибке откатывается.

Результат `created` означает, что строки сохранены, `exists` — что отчёт уже был создан, `no_data` — что поставок за месяц нет, `invalid_period` — что период неверен или ещё не завершён. Тексты ниже соответствуют [SQL-скрипту установки](../../../app/db/db_data/reports.sql).

### 6.1. Поставленные заготовки за месяц

```sql
CREATE OR REPLACE PROCEDURE create_monthly_workpiece_report(
    IN p_year INTEGER, IN p_month INTEGER, OUT result TEXT
)
LANGUAGE plpgsql
AS $$
DECLARE
    month_start DATE;
BEGIN
    IF p_year IS NULL OR p_year NOT BETWEEN 1 AND 9999
        OR p_month IS NULL OR p_month NOT BETWEEN 1 AND 12 THEN
        result := 'invalid_period';
        RETURN;
    END IF;
    month_start := make_date(p_year, p_month, 1);
    IF month_start >= date_trunc('month', CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Moscow') THEN
        result := 'invalid_period';
        RETURN;
    END IF;

    LOCK TABLE monthly_workpiece_report IN SHARE ROW EXCLUSIVE MODE;
    IF EXISTS (
        SELECT 1 FROM monthly_workpiece_report
        WHERE report_year = p_year AND report_month = p_month
    ) THEN
        result := 'exists';
        RETURN;
    END IF;

    INSERT INTO monthly_workpiece_report (
        report_year, report_month, workpiece_id, workpiece_name, price, quantity, total
    )
    SELECT p_year, p_month, w.id, w.name, item.price,
           SUM(item.quantity), SUM(item.price * item.quantity)
    FROM invoice AS i
    JOIN invoice_item AS item ON item.invoice_id = i.id
    JOIN workpiece AS w ON w.id = item.workpiece_id
    WHERE i.delivered_at >= (month_start::timestamp AT TIME ZONE 'Europe/Moscow')
      AND i.delivered_at < ((month_start + INTERVAL '1 month') AT TIME ZONE 'Europe/Moscow')
    GROUP BY w.id, w.name, item.price;

    IF FOUND THEN
        result := 'created';
    ELSE
        result := 'no_data';
    END IF;
END;
$$;
```

### 6.2. Поставки конкретного поставщика за месяц

```sql
CREATE OR REPLACE PROCEDURE create_monthly_supplier_report(
    IN p_year INTEGER, IN p_month INTEGER, OUT result TEXT
)
LANGUAGE plpgsql
AS $$
DECLARE
    month_start DATE;
BEGIN
    IF p_year IS NULL OR p_year NOT BETWEEN 1 AND 9999
        OR p_month IS NULL OR p_month NOT BETWEEN 1 AND 12 THEN
        result := 'invalid_period';
        RETURN;
    END IF;
    month_start := make_date(p_year, p_month, 1);
    IF month_start >= date_trunc('month', CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Moscow') THEN
        result := 'invalid_period';
        RETURN;
    END IF;

    LOCK TABLE monthly_supplier_report IN SHARE ROW EXCLUSIVE MODE;
    IF EXISTS (
        SELECT 1 FROM monthly_supplier_report
        WHERE report_year = p_year AND report_month = p_month
    ) THEN
        result := 'exists';
        RETURN;
    END IF;

    INSERT INTO monthly_supplier_report (
        report_year, report_month, supplier_id, supplier_name,
        workpiece_id, workpiece_name, price, quantity, total
    )
    SELECT p_year, p_month, s.id, s.company_name, w.id, w.name, item.price,
           SUM(item.quantity), SUM(item.price * item.quantity)
    FROM invoice AS i
    JOIN invoice_item AS item ON item.invoice_id = i.id
    JOIN workpiece AS w ON w.id = item.workpiece_id
    JOIN supplier AS s ON s.id = i.supplier_id
    WHERE i.delivered_at >= (month_start::timestamp AT TIME ZONE 'Europe/Moscow')
      AND i.delivered_at < ((month_start + INTERVAL '1 month') AT TIME ZONE 'Europe/Moscow')
    GROUP BY s.id, s.company_name, w.id, w.name, item.price;

    IF FOUND THEN
        result := 'created';
    ELSE
        result := 'no_data';
    END IF;
END;
$$;
```

### 6.3. Поступление заготовок по материалам за месяц

```sql
CREATE OR REPLACE PROCEDURE create_monthly_material_report(
    IN p_year INTEGER, IN p_month INTEGER, OUT result TEXT
)
LANGUAGE plpgsql
AS $$
DECLARE
    month_start DATE;
BEGIN
    IF p_year IS NULL OR p_year NOT BETWEEN 1 AND 9999
        OR p_month IS NULL OR p_month NOT BETWEEN 1 AND 12 THEN
        result := 'invalid_period';
        RETURN;
    END IF;
    month_start := make_date(p_year, p_month, 1);
    IF month_start >= date_trunc('month', CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Moscow') THEN
        result := 'invalid_period';
        RETURN;
    END IF;

    LOCK TABLE monthly_material_report IN SHARE ROW EXCLUSIVE MODE;
    IF EXISTS (
        SELECT 1 FROM monthly_material_report
        WHERE report_year = p_year AND report_month = p_month
    ) THEN
        result := 'exists';
        RETURN;
    END IF;

    INSERT INTO monthly_material_report (
        report_year, report_month, material, quantity, weight, total
    )
    SELECT p_year, p_month, w.material, SUM(item.quantity),
           SUM(w.weight * item.quantity), SUM(item.price * item.quantity)
    FROM invoice AS i
    JOIN invoice_item AS item ON item.invoice_id = i.id
    JOIN workpiece AS w ON w.id = item.workpiece_id
    WHERE i.delivered_at >= (month_start::timestamp AT TIME ZONE 'Europe/Moscow')
      AND i.delivered_at < ((month_start + INTERVAL '1 month') AT TIME ZONE 'Europe/Moscow')
    GROUP BY w.material;

    IF FOUND THEN
        result := 'created';
    ELSE
        result := 'no_data';
    END IF;
END;
$$;
```

## 7. Вопрос к рубежному контролю

Запрос возвращает результат по актуальным данным в момент выполнения. Отчёт формируется за определённый месяц, содержит агрегаты и сохраняется. При повторном просмотре отчёта система читает эти сохранённые данные.
