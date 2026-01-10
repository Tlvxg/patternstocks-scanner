-- Strategy Test Results Table
CREATE TABLE IF NOT EXISTS strategy_test_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    strategy_name TEXT NOT NULL,
    test_type TEXT NOT NULL CHECK (test_type IN ('backtest', 'monte_carlo', 'validation')),

    -- Performance Metrics
    win_rate NUMERIC,
    sharpe_ratio NUMERIC,
    total_trades INTEGER,
    robustness_score NUMERIC,
    production_readiness_score NUMERIC,

    -- Result Status
    passed BOOLEAN NOT NULL DEFAULT FALSE,

    -- Feedback
    warnings TEXT[] DEFAULT '{}',
    recommendations TEXT[] DEFAULT '{}',

    -- Full Results (stored as JSON)
    full_results JSONB DEFAULT '{}',

    -- Audit
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Strategy Production Status Table
CREATE TABLE IF NOT EXISTS strategy_production_status (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    strategy_name TEXT UNIQUE NOT NULL,

    -- Production Status
    is_production_ready BOOLEAN DEFAULT FALSE,
    last_validated_at TIMESTAMPTZ,

    -- Best Performance Metrics
    best_win_rate NUMERIC,
    best_sharpe_ratio NUMERIC,

    -- Tracking
    times_tested INTEGER DEFAULT 0,
    times_passed INTEGER DEFAULT 0,

    -- Audit
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_strategy_test_results_strategy_name
ON strategy_test_results(strategy_name);

CREATE INDEX IF NOT EXISTS idx_strategy_test_results_created_at
ON strategy_test_results(created_at DESC);

CREATE INDEX IF NOT EXISTS idx_strategy_test_results_passed
ON strategy_test_results(passed);

CREATE INDEX IF NOT EXISTS idx_strategy_production_status_ready
ON strategy_production_status(is_production_ready);

-- Enable Row Level Security (RLS)
ALTER TABLE strategy_test_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE strategy_production_status ENABLE ROW LEVEL SECURITY;

-- Allow service role to read/write (optional, for security)
-- These policies allow the service role (via Service Role Key) to access everything
CREATE POLICY "Service role can access test results" ON strategy_test_results
FOR ALL USING (auth.role() = 'service_role') WITH CHECK (auth.role() = 'service_role');

CREATE POLICY "Service role can access production status" ON strategy_production_status
FOR ALL USING (auth.role() = 'service_role') WITH CHECK (auth.role() = 'service_role');
