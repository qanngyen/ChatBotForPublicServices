DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = current_schema()
          AND table_name = 'procedure'
          AND column_name = 'name'
          AND character_maximum_length < 500
    ) THEN
        ALTER TABLE "procedure" ALTER COLUMN name TYPE varchar(500);
    END IF;
END;
$$;
