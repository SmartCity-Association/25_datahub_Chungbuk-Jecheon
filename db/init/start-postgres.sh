#!/usr/bin/env bash
set -euo pipefail

# Validate before initdb creates the volume. PostgreSQL role names are limited
# to 63 bytes and the four logins have separate privileges.
validate_role_names() {
    local LC_ALL=C setting name previous
    local -a role_names=()
    for setting in POSTGRES_USER ETL_DB_USER ANALYSIS_DB_USER PORTAL_DB_USER; do
        name=${!setting}
        if [[ -z $name || ${#name} -gt 63 ]]; then
            printf '%s must contain 1 to 63 bytes.\n' "$setting" >&2
            exit 1
        fi
        case "$name" in
            pg_*|public|none)
                printf '%s uses a reserved PostgreSQL role name.\n' "$setting" >&2
                exit 1 ;;
        esac
        for previous in "${role_names[@]}"; do
            if [[ $name == "$previous" ]]; then
                printf 'All four PostgreSQL account names must be distinct (check %s).\n' "$setting" >&2
                exit 1
            fi
        done
        role_names+=("$name")
    done
}

validate_role_names
exec docker-entrypoint.sh "$@"
