-- Optional Row-Level Security (RLS) policies for Supabase PostgreSQL deployments.
-- Apply after running `alembic upgrade head` on Supabase.

DO $$
DECLARE
    tbl text;
    tenant_tables text[] := ARRAY[
        'shop_members',
        'products',
        'suppliers',
        'supplier_prices',
        'inventory_batches',
        'stock_movements',
        'sales',
        'sale_items',
        'expenses',
        'budgets',
        'agent_runs',
        'agent_findings',
        'recommendations',
        'action_plans',
        'action_plan_items',
        'approval_events',
        'simulation_runs'
    ];
BEGIN
    ALTER TABLE shops ENABLE ROW LEVEL SECURITY;

    DROP POLICY IF EXISTS shops_member_read ON shops;
    CREATE POLICY shops_member_read ON shops
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1 FROM shop_members sm
                WHERE sm.shop_id = shops.id
                  AND sm.user_id = auth.uid()
                  AND sm.is_active = TRUE
            )
        );

    FOREACH tbl IN ARRAY tenant_tables LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY;', tbl);
        EXECUTE format('DROP POLICY IF EXISTS %I ON %I;', tbl || '_tenant_isolation', tbl);
        EXECUTE format(
            'CREATE POLICY %I ON %I FOR ALL USING (
                EXISTS (
                    SELECT 1 FROM shop_members sm
                    WHERE sm.shop_id = %I.shop_id
                      AND sm.user_id = auth.uid()
                      AND sm.is_active = TRUE
                )
            );',
            tbl || '_tenant_isolation',
            tbl,
            tbl
        );
    END LOOP;
END $$;
