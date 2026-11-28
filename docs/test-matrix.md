# Test matrix

Maps each item of the Stage 15 checklist to the automated tests that cover it. References are
backend/tests/FILE::TEST_FUNCTION or frontend/src/test/FILE::"title text". A backend test
(`tests/test_traceability.py`) fails if a referenced test no longer exists, so this file cannot silently rot.

"Covered" means the behaviour works as the tests describe. It does **not** mean the application is secure; see
`known-limitations.md`.

## Authentication

| Checklist item | Tests |
|---|---|
| Valid registration | `backend/tests/test_auth.py::test_valid_registration` |
| Duplicate email | `backend/tests/test_auth.py::test_duplicate_email_case_insensitive`, `backend/tests/test_security_edge_cases.py::test_concurrent_duplicate_registration_returns_conflict_not_500` |
| Incorrect credentials | `backend/tests/test_auth.py::test_generic_error_for_wrong_password_and_unknown_user`, `backend/tests/test_auth.py::test_session_requires_cookie` |
| Password hashing | `backend/tests/test_auth.py::test_password_stored_as_argon2id`, `backend/tests/test_security_edge_cases.py::test_weaker_legacy_hashes_are_upgraded_transparently_on_login`, `backend/tests/test_security_edge_cases.py::test_password_length_boundaries_are_enforced_by_the_server` |
| Password reset expiration | `backend/tests/test_auth.py::test_reset_token_expiration`, `backend/tests/test_auth.py::test_reset_token_is_single_use`, `backend/tests/test_security_edge_cases.py::test_consuming_a_reset_token_is_atomic_so_only_one_caller_can_win` |
| Session expiration | `backend/tests/test_auth.py::test_session_expiration`, `backend/tests/test_auth.py::test_absolute_session_lifetime_cap` |
| Session revocation | `backend/tests/test_auth.py::test_logout_revokes_server_side_and_blocks_reuse`, `backend/tests/test_sessions.py::test_revoke_other_session_signs_that_browser_out`, `backend/tests/test_sessions.py::test_change_password_rotates_session_and_signs_out_others` |

## Authorization

| Checklist item | Tests |
|---|---|
| User accessing own profile | `backend/tests/test_rbac.py::test_user_reads_and_updates_own_profile` |
| User accessing another user's data | `backend/tests/test_sessions.py::test_cannot_revoke_another_users_session`, `backend/tests/test_profile.py::test_activity_lists_only_own_events_without_internal_fields` |
| User accessing admin endpoint | `backend/tests/test_rbac.py::test_user_denied_on_every_admin_endpoint_and_attempts_are_audited`, `backend/tests/test_events.py::test_export_requires_the_export_permission` |
| Admin accessing permitted endpoints | `backend/tests/test_rbac.py::test_admin_can_reach_admin_endpoints`, `backend/tests/test_events.py::test_export_is_csv_with_expected_columns_and_headers` |
| Attempted privilege escalation | `backend/tests/test_rbac.py::test_user_cannot_escalate_own_role`, `backend/tests/test_rbac.py::test_protected_fields_cannot_be_mass_assigned`, `backend/tests/test_rbac.py::test_public_registration_can_never_create_an_admin`, `backend/tests/test_rbac.py::test_last_active_admin_cannot_be_demoted` |

## Application security

| Checklist item | Tests |
|---|---|
| SQL injection payloads | `backend/tests/test_security_edge_cases.py::test_sql_injection_payloads_on_public_endpoints`, `backend/tests/test_security_edge_cases.py::test_sql_injection_payloads_on_admin_query_parameters`, `backend/tests/test_rbac.py::test_like_wildcards_in_search_are_treated_literally` |
| XSS payloads | `backend/tests/test_security_edge_cases.py::test_xss_payloads_are_stored_inertly_and_served_as_json_only`, `backend/tests/test_security_edge_cases.py::test_payloads_in_urls_and_params_are_never_reflected`, `frontend/src/test/a11y_and_xss.test.tsx::"admin user table"`, `frontend/src/test/a11y_and_xss.test.tsx::"audit metadata, event user email and IP cells"`, `frontend/src/test/hardening.test.tsx::"dangerous patterns are absent from the source"` |
| CSRF failures | `backend/tests/test_csrf.py::test_state_change_without_token_is_blocked`, `backend/tests/test_csrf.py::test_token_is_bound_to_the_session`, `backend/tests/test_csrf.py::test_cross_site_origin_is_blocked_even_for_login` |
| Brute-force simulation | `backend/tests/test_auth.py::test_progressive_throttling_blocks_even_correct_password`, `backend/tests/test_security_edge_cases.py::test_ip_level_throttle_blocks_password_spraying_across_many_accounts`, `backend/tests/test_security_edge_cases.py::test_account_throttle_follows_the_account_across_many_addresses`, `backend/tests/test_security_edge_cases.py::test_throttled_attempts_are_not_recorded_so_attackers_cannot_extend_a_delay` |
| Rate-limit enforcement | `backend/tests/test_hardening.py::test_registration_is_limited_per_ip`, `backend/tests/test_hardening.py::test_password_reset_endpoints_are_limited_per_ip`, `backend/tests/test_hardening.py::test_global_limit_applies_to_all_api_calls_but_not_health`, `backend/tests/test_hardening.py::test_each_ip_address_has_its_own_budget` |
| Cookie configuration | `backend/tests/test_auth.py::test_login_sets_secure_cookie_and_session_works`, `backend/tests/test_hardening.py::test_session_cookie_is_secure_in_production` |
| Suspended account access | `backend/tests/test_auth.py::test_suspended_account_cannot_login_or_use_session`, `backend/tests/test_rbac.py::test_suspend_blocks_sessions_and_login_then_reactivate` |
| Audit log integrity | `backend/tests/test_events.py::test_database_rejects_update_of_an_audit_row`, `backend/tests/test_events.py::test_database_rejects_delete_of_an_audit_row`, `backend/tests/test_events.py::test_orm_refuses_to_modify_or_delete_audit_rows`, `backend/tests/test_events.py::test_migrations_install_the_same_guard`, `backend/tests/test_events.py::test_audit_rows_are_created_in_exactly_one_place` |

## Additional hardening (beyond the checklist)

| Area | Tests |
|---|---|
| Security headers | `backend/tests/test_hardening.py::test_headers_on_success_error_validation_and_unauthenticated_responses`, `backend/tests/test_hardening.py::test_hsts_and_no_docs_in_production` |
| Request size and type limits | `backend/tests/test_hardening.py::test_oversized_body_is_rejected_before_parsing`, `backend/tests/test_hardening.py::test_non_json_bodies_are_refused` |
| Safe error handling | `backend/tests/test_hardening.py::test_unhandled_errors_leak_nothing_but_carry_a_reference`, `backend/tests/test_hardening.py::test_validation_errors_still_never_echo_input` |
| Production configuration | `backend/tests/test_hardening.py::test_unsafe_production_settings_are_each_reported`, `backend/tests/test_hardening.py::test_process_refuses_to_start_in_production_with_unsafe_settings` |
| Data minimisation | `backend/tests/test_hardening.py::test_cleanup_removes_only_stale_security_data` |
| CSV export safety | `backend/tests/test_events.py::test_csv_cells_cannot_start_a_formula`, `backend/tests/test_events.py::test_export_is_itself_audited_and_excludes_its_own_record` |
| Real concurrency (PostgreSQL only) | `backend/tests/test_postgres.py::test_two_admins_demoting_each_other_at_once_cannot_leave_zero_admins`, `backend/tests/test_postgres.py::test_only_one_of_many_simultaneous_reset_attempts_can_consume_a_token`, `backend/tests/test_postgres.py::test_simultaneous_registrations_of_one_email_create_exactly_one_account`, `backend/tests/test_postgres.py::test_migrations_install_and_remove_the_guard_on_a_fresh_postgres_database` |
| Documentation matches the code | `backend/tests/test_docs_in_sync.py::test_committed_api_documentation_matches_the_code`, `backend/tests/test_docs_in_sync.py::test_committed_database_documentation_matches_the_models`, `backend/tests/test_docs_in_sync.py::test_every_setting_is_documented_in_the_deployment_guide_and_env_example`, `backend/tests/test_events.py::test_committed_event_docs_match_the_code` |
| API contract (frontend ↔ backend) | `backend/tests/test_events.py::test_committed_openapi_schema_matches_the_code`, `frontend/src/test/contract.test.ts::"auth.login"`, `frontend/src/test/contract.test.ts::"admin.setStatus"` |

## Frontend checklist

| Checklist item | Tests |
|---|---|
| Form validation | `frontend/src/test/utils.test.ts::"password policy (mirrors the server)"`, `frontend/src/test/app.test.tsx::"validates on the client before calling the API"`, `frontend/src/test/app.test.tsx::"catches mismatched and weak passwords before submitting"` |
| Login and registration | `frontend/src/test/app.test.tsx::"signs in and lands on the dashboard"`, `frontend/src/test/app.test.tsx::"registers (sending no role) and returns to sign in"`, `frontend/src/test/app.test.tsx::"offers no way to choose a role"` |
| Route protection | `frontend/src/test/app.test.tsx::"sends anonymous visitors to sign in"`, `frontend/src/test/app.test.tsx::"denies a role the user does not have"`, `frontend/src/test/admin.test.tsx::"shows access denied to a standard user and never calls the admin API"` |
| Session expiration | `frontend/src/test/app.test.tsx::"shows the session-expired page when the session has ended"`, `frontend/src/test/app.test.tsx::"flips to the expired page when the API reports the session is gone mid-use"` |
| Error states | `frontend/src/test/app.test.tsx::"shows an error state with retry when loading fails"`, `frontend/src/test/admin.test.tsx::"shows an error state with retry"` |
| Responsive layouts (partial) | `frontend/src/test/app.test.tsx::"mobile navigation drawer opens, navigates and closes"`, `frontend/src/test/app.test.tsx::"public mobile menu toggles"` |
| Accessibility (structural) | `frontend/src/test/a11y_and_xss.test.tsx::"accessibility (axe-core, structural rules)"`, `frontend/src/test/a11y_and_xss.test.tsx::"the confirmation dialog is exposed as a modal dialog"` |

**Responsive layouts are only partly tested.** jsdom has no layout engine, so these tests check that the menus open and
close, not how pages look at phone or tablet widths. That needs a real browser and has not been done.
**Colour contrast is not tested** for the same reason.

## Mutation checks

Passing tests only mean something if they can fail. Two tools deliberately break one security property at a time in a
throw-away copy of the code and confirm the suite goes red:

- `backend/tools/mutation_check.py`: 44 mutations (CSRF off, revoked sessions accepted, plaintext tokens, permission
  bypass, audit guard removed, size limits removed, ...). First run: 41 caught. The 3 survivors exposed real gaps
  (password minimum length, an ineffective test of identifier redaction, atomic single-use of reset tokens), now covered.
  **Result: 44 of 44 caught.**
- `frontend/tools/mutation_check.py`: 11 mutations (role guard removed, CSRF token mishandled or put in localStorage,
  open redirect, token left in the URL, hostile data rendered as HTML, confirmation dialog skipped, ...). First run: 10
  caught; the survivor (client-side password length boundary) is now covered. **Result: 11 of 11 caught.**

One mutation was also verified by hand on PostgreSQL: removing the row lock from the last-administrator check makes the race test fail (both administrators demote each other, leaving none).

Not covered by either check: timing equalisation for unknown emails (no timing test exists), races other than the three above, and anything that needs a browser.
