SET LOCAL search_path = university, public;

INSERT INTO citizenship (citizenship_name) VALUES ('Российская Федерация') ON CONFLICT DO NOTHING;
INSERT INTO department (department_name, short_name, department_type)
VALUES ('Факультет информатики и вычислительной техники', 'ФИиВТ', 'Факультет') ON CONFLICT DO NOTHING;
INSERT INTO specialty (specialty_code, specialty_name, short_name)
VALUES ('09.03.04', 'Программная инженерия', 'ПС') ON CONFLICT DO NOTHING;
INSERT INTO study_group (group_name, course, group_number, department_id, specialty_id)
SELECT 'ПС-43', 4, 3, department_id, specialty_id FROM department CROSS JOIN specialty
WHERE department_name = 'Факультет информатики и вычислительной техники' AND specialty_code = '09.03.04'
ON CONFLICT DO NOTHING;

INSERT INTO student (account_id, student_number, last_name, first_name, middle_name, is_male,
                     birth_date, birth_place, citizenship_id)
SELECT "Id", substring("Login" from 2), 'Примерова', 'Анна', 'Ивановна', false, '2005-04-15', 'Йошкар-Ола', citizenship_id
FROM "Accounts" CROSS JOIN citizenship WHERE "Login" = 's000123250' AND citizenship_name = 'Российская Федерация'
ON CONFLICT (account_id) DO NOTHING;
INSERT INTO employee (account_id, last_name, first_name, middle_name, is_male,
                      birth_date, birth_place, citizenship_id)
SELECT "Id", 'Примеров', 'Павел', 'Олегович', true, '1987-02-01', 'Казань', citizenship_id
FROM "Accounts" CROSS JOIN citizenship WHERE "Login" = 'demo.employee' AND citizenship_name = 'Российская Федерация'
ON CONFLICT (account_id) DO NOTHING;

INSERT INTO workplan_subject_item VALUES (1, 'Основы программирования'), (2, 'Математика'), (3, 'Физика')
ON CONFLICT DO NOTHING;

DO $$
DECLARE demo_id int;
BEGIN
    SELECT student_id INTO STRICT demo_id FROM student JOIN "Accounts" ON "Id" = account_id
        WHERE "Login" = 's000123250';
    INSERT INTO student_contact VALUES (demo_id, '+7 (000) 000-00-01', 'student@example.invalid',
        'г. Йошкар-Ола, ул. Тестовая, д. 1', 'г. Йошкар-Ола, ул. Учебная, д. 0') ON CONFLICT DO NOTHING;
    INSERT INTO student_document VALUES (demo_id, '0000', '000000', 'Тестовое подразделение', '2025-05-01',
        '000-000', '000000000001', '000-000-000 00') ON CONFLICT DO NOTHING;
    INSERT INTO student_dormitory VALUES (demo_id, '3', '302', 'г. Йошкар-Ола, ул. Учебная, д. 0', '2023-08-31')
        ON CONFLICT DO NOTHING;
    INSERT INTO student_education (student_id, group_id, education_form, education_level, funding_type,
        enrollment_date, graduation_date, record_book_number, contract_number, contract_date, student_status)
    SELECT demo_id, group_id, 'очная', 'бакалавриат', 'Договор', '2023-09-01', '2027-06-30',
        'ПС-0001', 'ТЕСТ-001', '2023-08-15', 'Обучается' FROM study_group WHERE group_name = 'ПС-43'
    ON CONFLICT DO NOTHING;
    IF NOT EXISTS (SELECT FROM student_session_mark WHERE student_id = demo_id) THEN
        INSERT INTO student_session_mark (student_id, workplan_subject_item_id, dict_mark_id)
        VALUES (demo_id, 1, 7), (demo_id, 2, 1), (demo_id, 3, 2);
    END IF;
END $$;
