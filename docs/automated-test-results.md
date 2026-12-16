# Результати автоматизованого тестування

## Запуск

З кореня проєкту:

```bash
python -m unittest discover -s tests -v
```

Зовнішніх бібліотек не потрібно. Запуск не змінює основні дані: змінна `PRINTSHOP_DB` ще до імпорту `database` вказує на тимчасовий файл, а кожен тест SQLite створює окрему базу в тимчасовій папці й видаляє її після себе (`tests/helpers.py`). Діалоги тестуються з підміненим вводом (`builtins.input`), тому тести не очікують введення з клавіатури.

## Склад тестів

| Файл | Що перевіряє | Тестів |
|------|--------------|--------|
| `test_models.py` | **Класи:** атрибути й `__str__` клієнта, формула вартості позиції (2.00 + 0.70 + 3.00) × 500 = 2850.00, округлення, сума замовлення й перерахунок при видаленні позиції, початкові значення замовлення | 7 |
| `test_business_rules.py` | **Бізнес-логіка:** повний цикл статусів, друк лише з позиціями (BR-2), заборона додавання позицій після початку друку, скасування лише нового, видача лише готового й лише раз, пропуск етапу, матриця 25 переходів (рівно 4 дозволені) | 8 |
| `test_errors.py` | **Помилкові ситуації:** порожнє ім'я, межі телефону (6/7/15/16 цифр), літери в телефоні, email, межі тиражу (0, -5, 1, 1 000 000, 1 000 001), від'ємна ціна, верхня межа терміну, параметри не з тієї категорії, сміттєве введення чисел (`abc`, `--1`, `1e3`, завеликі числа) | 11 |
| `test_database.py` | **SQLite:** INSERT і SELECT, збереження замовлення з позицією й історією, повторне відкриття файлу БД (прайс не задвоюється), 5 таблиць; UNIQUE, FOREIGN KEY, CHECK, тригер, заборона видалення клієнта із замовленнями й замовлення в друці; відкат транзакції, узгодженість статусу та історії, застарілий статус; матриця 25 переходів для функції БД і тригера; пошук без урахування регістру, український алфавіт, захист від SQL-ін'єкції | 18 |
| `test_services.py` | Звіт (кількість за статусами, виручка лише з виданих), розрахунок вартості замовлення, порожні та неіснуючі дані, єдиний формат повідомлень про заборонене видалення | 7 |
| `test_menu.py` | Цикл меню: вихід `0`, неправильні пункти (`99`, `abc`, порожній, `-1`, `1.5`), повторний вибір пунктів, додавання клієнта через меню в тестову БД, кінець вводу | 6 |
| **Разом** | | **57** |

Мінімальні вимоги (8 тестів: 2 для класів, 2 для бізнес-логіки, 2 для помилок, 2 для SQLite) виконані з великим запасом: 7, 8, 11 і 18 тестів відповідно.

## Результат запуску

Фінальний запуск (2026-12-16, Python 3.13.18, SQLite 3.53.1):

```
test_cancel_only_from_new (test_business_rules.StatusFlowTests.test_cancel_only_from_new) ... ok
test_deadline_not_before_creation_date (test_business_rules.StatusFlowTests.test_deadline_not_before_creation_date) ... ok
test_deliver_only_from_ready_and_only_once (test_business_rules.StatusFlowTests.test_deliver_only_from_ready_and_only_once) ... ok
test_full_cycle_new_to_delivered_sets_closed_at (test_business_rules.StatusFlowTests.test_full_cycle_new_to_delivered_sets_closed_at) ... ok
test_jobs_cannot_be_added_after_print_started (test_business_rules.StatusFlowTests.test_jobs_cannot_be_added_after_print_started) ... ok
test_print_requires_at_least_one_job (test_business_rules.StatusFlowTests.test_print_requires_at_least_one_job) ... ok
test_skipping_a_stage_is_rejected (test_business_rules.StatusFlowTests.test_skipping_a_stage_is_rejected) ... ok
test_exactly_four_of_25_transitions_are_allowed (test_business_rules.TransitionTableTests.test_exactly_four_of_25_transitions_are_allowed) ... ok
test_check_constraints_reject_direct_bad_inserts (test_database.ConstraintTests.test_check_constraints_reject_direct_bad_inserts) ... ok
test_client_with_orders_cannot_be_deleted (test_database.ConstraintTests.test_client_with_orders_cannot_be_deleted) ... ok
test_deleting_order_removes_its_jobs_only_when_allowed (test_database.ConstraintTests.test_deleting_order_removes_its_jobs_only_when_allowed) ... ok
test_duplicate_phone_rejected_and_nothing_saved (test_database.ConstraintTests.test_duplicate_phone_rejected_and_nothing_saved) ... ok
test_foreign_key_rejects_order_for_missing_client (test_database.ConstraintTests.test_foreign_key_rejects_order_for_missing_client) ... ok
test_trigger_blocks_direct_illegal_status_update (test_database.ConstraintTests.test_trigger_blocks_direct_illegal_status_update) ... ok
test_data_survives_reopening_the_database_file (test_database.SaveAndReadTests.test_data_survives_reopening_the_database_file) ... ok
test_database_has_five_related_tables (test_database.SaveAndReadTests.test_database_has_five_related_tables) ... ok
test_insert_client_generates_id_and_select_returns_same_data (test_database.SaveAndReadTests.test_insert_client_generates_id_and_select_returns_same_data) ... ok
test_order_with_job_saved_with_total_and_history (test_database.SaveAndReadTests.test_order_with_job_saved_with_total_and_history) ... ok
test_search_is_case_insensitive_for_cyrillic (test_database.SearchTests.test_search_is_case_insensitive_for_cyrillic) ... ok
test_sort_by_name_follows_ukrainian_alphabet (test_database.SearchTests.test_sort_by_name_follows_ukrainian_alphabet) ... ok
test_sql_text_in_name_is_stored_as_plain_text (test_database.SearchTests.test_sql_text_in_name_is_stored_as_plain_text) ... ok
test_unknown_sort_column_is_rejected_not_injected (test_database.SearchTests.test_unknown_sort_column_is_rejected_not_injected) ... ok
test_failed_job_insert_rolls_back_order_total (test_database.TransactionTests.test_failed_job_insert_rolls_back_order_total) ... ok
test_stale_status_is_rejected (test_database.TransactionTests.test_stale_status_is_rejected) ... ok
test_status_change_and_history_saved_together (test_database.TransactionTests.test_status_change_and_history_saved_together) ... ok
test_database_function_and_trigger_agree_with_model_on_all_25_pairs (test_database.TransitionMatrixTests.test_database_function_and_trigger_agree_with_model_on_all_25_pairs) ... ok
test_garbage_floats_rejected (test_errors.ConsoleInputErrorTests.test_garbage_floats_rejected) ... ok
test_garbage_integers_rejected_with_message (test_errors.ConsoleInputErrorTests.test_garbage_integers_rejected_with_message) ... ok
test_valid_integers_accepted (test_errors.ConsoleInputErrorTests.test_valid_integers_accepted) ... ok
test_deadline_upper_limit (test_errors.ValidationErrorTests.test_deadline_upper_limit) ... ok
test_empty_client_name_rejected (test_errors.ValidationErrorTests.test_empty_client_name_rejected) ... ok
test_invalid_email_rejected (test_errors.ValidationErrorTests.test_invalid_email_rejected) ... ok
test_negative_price_in_price_list_rejected (test_errors.ValidationErrorTests.test_negative_price_in_price_list_rejected) ... ok
test_phone_length_limits (test_errors.ValidationErrorTests.test_phone_length_limits) ... ok
test_phone_with_letters_rejected (test_errors.ValidationErrorTests.test_phone_with_letters_rejected) ... ok
test_price_parameters_must_come_from_right_categories (test_errors.ValidationErrorTests.test_price_parameters_must_come_from_right_categories) ... ok
test_quantity_limits (test_errors.ValidationErrorTests.test_quantity_limits) ... ok
test_adding_client_through_menu_saves_to_test_database (test_menu.MenuTests.test_adding_client_through_menu_saves_to_test_database) ... ok
test_end_of_input_exits_without_crash (test_menu.MenuTests.test_end_of_input_exits_without_crash) ... ok
test_exit_command_stops_the_loop (test_menu.MenuTests.test_exit_command_stops_the_loop) ... ok
test_invalid_choices_show_messages_and_loop_continues (test_menu.MenuTests.test_invalid_choices_show_messages_and_loop_continues) ... ok
test_menu_has_at_least_eight_functional_items (test_menu.MenuTests.test_menu_has_at_least_eight_functional_items) ... ok
test_repeated_selection_of_items_works (test_menu.MenuTests.test_repeated_selection_of_items_works) ... ok
test_client_attributes_and_str (test_models.ClientTests.test_client_attributes_and_str) ... ok
test_client_without_email_is_valid (test_models.ClientTests.test_client_without_email_is_valid) ... ok
test_new_order_defaults (test_models.OrderTests.test_new_order_defaults) ... ok
test_order_str_mentions_id_and_status (test_models.OrderTests.test_order_str_mentions_id_and_status) ... ok
test_total_is_sum_of_jobs_and_recalculated_on_removal (test_models.OrderTests.test_total_is_sum_of_jobs_and_recalculated_on_removal) ... ok
test_price_is_sum_of_parameters_times_quantity (test_models.PrintJobTests.test_price_is_sum_of_parameters_times_quantity) ... ok
test_price_rounds_to_kopecks (test_models.PrintJobTests.test_price_rounds_to_kopecks) ... ok
test_cost_shows_each_job_and_total (test_services.CostCalculationTests.test_cost_shows_each_job_and_total) ... ok
test_order_without_jobs_gets_message (test_services.CostCalculationTests.test_order_without_jobs_gets_message) ... ok
test_unknown_order_id_gets_message (test_services.CostCalculationTests.test_unknown_order_id_gets_message) ... ok
test_forbidden_deletions_use_consistent_capitalised_messages (test_services.MessageTests.test_forbidden_deletions_use_consistent_capitalised_messages) ... ok
test_report_counts_orders_by_status_and_sums_only_delivered (test_services.ReportTests.test_report_counts_orders_by_status_and_sums_only_delivered) ... ok
test_report_dialog_prints_revenue (test_services.ReportTests.test_report_dialog_prints_revenue) ... ok
test_report_on_empty_database_is_zero (test_services.ReportTests.test_report_on_empty_database_is_zero) ... ok

----------------------------------------------------------------------
Ran 57 tests in 0.531s

OK
```

**Підсумок: виконано 57 тестів, пройдено 57, помилок 0, збоїв 0.**

## Історія запусків

| Запуск | Коли | Тестів | Результат |
|--------|------|--------|-----------|
| 1 | Етап 18, початковий набір (без `test_services.py`) | 50 | OK |
| 2 | Етап 19, після виправлення дефектів DEF-001 і DEF-002 і додавання 7 тестів у `test_services.py` | 57 | OK |
| 3 | Повторні запуски підряд для перевірки повторюваності | 57 | OK, OK |

Під час написання тестів виправлялись помилки в самих тестах: перший запуск тестів меню завис, бо діалоги читають `input()` напряму, а ввід було підмінено лише в циклі меню (тепер підмінено обидва місця), і кілька тестів мали хибні очікування (регулярний вираз для повідомлення про межу терміну, кількість показів меню). Помилок у коді програми автотести не виявили: DEF-001 і DEF-002 знайдено ручним тестуванням (`docs/bug-reports.md`), після виправлення для них додано автотести.

## Перевірка вимог до тестів

**Не змінюють основні дані.** Перед запуском створено файл `data/printshop.db` з контрольною таблицею; його хеш SHA-256 до і після двох запусків усіх тестів збігся. Після запусків нових файлів у проєкті не з'являється, тимчасові бази видаляються.

**Повторювані.** Тести не залежать від порядку виконання і від поточної дати (дата створення замовлень у тестах фіксована, 2026-12-15), кожен тест створює власну базу. Запуск повторено кілька разів з однаковим результатом.

**Перевіряють реальну поведінку.** Тести викликають справжні класи, функції `database.py` і діалоги, а перевірки порівнюють конкретні значення (суми, статуси, тексти повідомлень, кількість рядків у таблицях). Щоб переконатися, що тести справді ловлять помилки, у код навмисно вносились поломки (після кожної код відновлювався й порівнювався з копією):

| Поломка в коді | Результат запуску |
|----------------|-------------------|
| Формула вартості `× тираж` змінена на `× тираж + 1` | FAILED, 5 тестів |
| Мінімум цифр у телефоні 7 → 6 | FAILED, 1 тест |
| Синтаксична помилка в запиті видалення замовлення | FAILED, 1 помилка |
| `PRAGMA foreign_keys = OFF` | FAILED, 3 тести |
| Код відновлено | OK |

Ці перевірки виконувались на наборі з 50 тестів (до додавання `test_services.py`).

## Обмеження

- Автотести не запускають `main.py` як окремий процес; наскрізні запуски програми виконані вручну й описані в `docs/manual-test-results.md`.
- Тести перевірено лише на Python 3.13.
