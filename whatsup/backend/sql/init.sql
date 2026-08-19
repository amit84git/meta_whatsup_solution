-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS "vector";
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Create function to set app.tenant_id for RLS
CREATE OR REPLACE FUNCTION set_tenant_id(tenant_id UUID) RETURNS VOID AS $$
BEGIN
    PERFORM set_config('app.tenant_id', tenant_id::TEXT, FALSE);
END;
$$ LANGUAGE plpgsql;
