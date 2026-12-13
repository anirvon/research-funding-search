#!/usr/bin/env bash
# Run the funding search from any folder and open the final report.
set -u

project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)" || exit 1
if [ "$#" -gt 0 ]; then
    exec bash "$project_dir/scripts/run_search.sh" "$@"
fi

cd -- "$project_dir" || exit 1
while true; do
    echo
    echo "Research funding search"
    echo "Select a search configuration"
    echo
    echo "  1. Particle physics, software and AI"
    echo "  2. Hawaii coral research"
    echo "  3. General research"
    echo "  4. Personal configuration (search_config/search.local.json)"
    echo "  5. Other configuration file"
    echo
    echo "  0. Exit"
    echo
    printf 'Enter your choice: '
    IFS=$'\r' read -r choice || exit 0
    case "$choice" in
        1) settings="search_config/examples/physics.json" ;;
        2) settings="search_config/examples/hawaii-corals.json" ;;
        3) settings="search_config/search.json" ;;
        4) settings="search_config/search.local.json" ;;
        5)
            printf 'Enter the JSON file path (for example, search_config/local/field-project.json): '
            IFS=$'\r' read -r settings || exit 0
            [ -n "$settings" ] || continue
            settings="${settings%\"}"
            settings="${settings#\"}"
            if [[ "$settings" == [A-Za-z]:* || "$settings" == *\\* ]] && command -v wslpath >/dev/null 2>&1; then
                settings="$(wslpath -u "$settings")" || continue
            fi
            ;;
        0) exit 0 ;;
        *) echo "Enter a number from 0 to 5."; continue ;;
    esac
    if [ -f "$settings" ]; then
        break
    fi
    echo "Cannot find $settings. Choose another file or copy an example to this path."
done

echo "Starting the funding search with $settings. A live search can take several minutes."
bash "$project_dir/scripts/run_search.sh" --config="$settings"
search_exit=$?

if [ "$search_exit" -eq 0 ] || [ "$search_exit" -eq 2 ]; then
    report="$project_dir/FUNDING_REPORT.html"
    if [ -f "$report" ]; then
        printf '\nFinal report: %s\n' "$report"
        if command -v wslview >/dev/null 2>&1; then
            wslview "$report" >/dev/null 2>&1 || printf 'Open FUNDING_REPORT.html to read the report.\n'
        elif command -v explorer.exe >/dev/null 2>&1 && command -v wslpath >/dev/null 2>&1; then
            # Explorer can return a nonzero status after it opens a file.
            explorer.exe "$(wslpath -w "$report")" >/dev/null 2>&1
        elif command -v xdg-open >/dev/null 2>&1; then
            xdg-open "$report" >/dev/null 2>&1 || printf 'Open FUNDING_REPORT.html to read the report.\n'
        else
            printf 'Open FUNDING_REPORT.html in a browser to read the report.\n'
        fi
    fi
fi

exit "$search_exit"
