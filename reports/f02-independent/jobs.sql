-- Test stack only. Record the UTC epoch before running the live E2E subset.
-- psql -X -qAt -v start=... -f jobs.sql
SELECT jsonb_build_object(
 'status',status, 'version',report->'evidence_policy','job_attempts',attempts,
 'reason',report#>>'{decision,reason}', 'stop_reason',report->'stop_reason',
 'activity',report->'activity','observations',report#>'{decision,observations}',
 'readers', (select jsonb_agg(jsonb_build_array(x->'task',x->'status')) from jsonb_array_elements(report->'model_actions') x),
 'sources',(select jsonb_agg(x->'status') from jsonb_array_elements(report->'sources') x),
 'top',jsonb_array_length(report->'leads'),
 'hard_matches',(select count(*) from jsonb_array_elements(report->'leads') l where l->>'match_group'='MATCHES_LISTING'),
 'cost_cards',(select count(*) from jsonb_array_elements(report->'leads') l where jsonb_typeof(l->'cost')='object'),
 'complete_cost_cards',(select count(*) from jsonb_array_elements(report->'leads') l where l#>>'{cost,complete}'='true')
) FROM research_jobs WHERE created_at>:'start'::double precision ORDER BY created_at;
