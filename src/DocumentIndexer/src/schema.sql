CREATE TABLE IF NOT EXISTS kb_catalog (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    url text NOT NULL UNIQUE, title text NOT NULL, filename text NOT NULL,
    checksum text, etag text, available boolean NOT NULL DEFAULT true
);
CREATE TABLE IF NOT EXISTS kb_documents (
    id uuid PRIMARY KEY, title text NOT NULL, filename text NOT NULL,
    document_date date, checksum text NOT NULL, source text,
    status text NOT NULL CHECK (status IN ('queued','indexing','ready','failed','deleting')),
    error_code text, payload bytea, created_at timestamptz NOT NULL DEFAULT now(),
    ocr_applied boolean NOT NULL DEFAULT false,
    effective_date date,
    catalog_id uuid REFERENCES kb_catalog(id)
);
CREATE INDEX IF NOT EXISTS kb_documents_catalog_id ON kb_documents(catalog_id);
CREATE INDEX IF NOT EXISTS kb_catalog_checksum ON kb_catalog(checksum);
CREATE TABLE IF NOT EXISTS kb_document_relations (
    document_id uuid NOT NULL REFERENCES kb_documents(id) ON DELETE CASCADE,
    target_document_id uuid NOT NULL REFERENCES kb_documents(id) ON DELETE CASCADE,
    PRIMARY KEY (document_id, target_document_id),
    CHECK (document_id <> target_document_id)
);
CREATE INDEX IF NOT EXISTS kb_relations_target ON kb_document_relations(target_document_id);
CREATE UNIQUE INDEX IF NOT EXISTS kb_active_checksum ON kb_documents(checksum) WHERE status <> 'failed';
CREATE TABLE IF NOT EXISTS kb_sync (id boolean PRIMARY KEY DEFAULT true, refreshed timestamptz, error text);
CREATE OR REPLACE FUNCTION kb_notify() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM pg_notify('kb_changes', '');
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS kb_changes ON kb_documents;
CREATE TRIGGER kb_changes AFTER INSERT OR UPDATE OR DELETE ON kb_documents
FOR EACH STATEMENT EXECUTE FUNCTION kb_notify();
