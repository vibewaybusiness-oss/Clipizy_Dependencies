#!/bin/bash

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VRAM_SETTINGS_FILE="$ROOT_DIR/vram_settings.json"

if [ ! -f "$VRAM_SETTINGS_FILE" ]; then
    echo "⚠️  VRAM settings file not found: $VRAM_SETTINGS_FILE"
    return 1
fi

if ! command -v jq >/dev/null 2>&1; then
    echo "⚠️  jq not found. Installing jq for JSON parsing..."
    if command -v apt-get >/dev/null 2>&1; then
        sudo apt-get update -qq && sudo apt-get install -y -qq jq >/dev/null 2>&1
    elif command -v yum >/dev/null 2>&1; then
        sudo yum install -y -q jq >/dev/null 2>&1
    else
        echo "❌ Cannot install jq automatically. Please install jq manually."
        return 1
    fi
fi

get_vram_allocation() {
    local worker_name="$1"
    local vram_gb=$(jq -r ".vram_allocations.${worker_name}.vram_gb" "$VRAM_SETTINGS_FILE" 2>/dev/null)
    if [ "$vram_gb" = "null" ] || [ -z "$vram_gb" ]; then
        echo ""
    else
        echo "$vram_gb"
    fi
}

get_worker_config() {
    local config_name="${1:-all}"
    jq -r ".worker_configurations.${config_name}.enabled_workers[]" "$VRAM_SETTINGS_FILE" 2>/dev/null
}

calculate_comfyui_vram() {
    local total_vram=0
    local reserved_vram=0
    
    if command -v nvidia-smi >/dev/null 2>&1; then
        total_vram=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | awk '{print $1/1024}')
    fi
    
    local analyzer_vram=$(get_vram_allocation "analyzer")
    local ollama_vram=$(get_vram_allocation "ollama")
    
    if [ -n "$analyzer_vram" ] && [ "$analyzer_vram" != "elastic" ] && [ "$analyzer_vram" != "null" ]; then
        if command -v python3 >/dev/null 2>&1; then
            reserved_vram=$(python3 -c "print($reserved_vram + $analyzer_vram)")
        elif command -v bc >/dev/null 2>&1; then
            reserved_vram=$(echo "$reserved_vram + $analyzer_vram" | bc)
        else
            reserved_vram=$(awk "BEGIN {print $reserved_vram + $analyzer_vram}")
        fi
    fi
    
    if [ -n "$ollama_vram" ] && [ "$ollama_vram" != "elastic" ] && [ "$ollama_vram" != "null" ]; then
        if command -v python3 >/dev/null 2>&1; then
            reserved_vram=$(python3 -c "print($reserved_vram + $ollama_vram)")
        elif command -v bc >/dev/null 2>&1; then
            reserved_vram=$(echo "$reserved_vram + $ollama_vram" | bc)
        else
            reserved_vram=$(awk "BEGIN {print $reserved_vram + $ollama_vram}")
        fi
    fi
    
    if [ -z "$total_vram" ] || [ "$total_vram" = "0" ]; then
        echo "elastic"
    else
        local available_vram=0
        if command -v python3 >/dev/null 2>&1; then
            available_vram=$(python3 -c "print($total_vram - $reserved_vram)")
        elif command -v bc >/dev/null 2>&1; then
            available_vram=$(echo "$total_vram - $reserved_vram" | bc)
        else
            available_vram=$(awk "BEGIN {print $total_vram - $reserved_vram}")
        fi
        
        if [ -n "$available_vram" ] && [ "$(echo "$available_vram > 0" | awk '{print ($1 > 0)}')" = "1" ]; then
            echo "$available_vram"
        else
            echo "elastic"
        fi
    fi
}

export_vram_env() {
    local worker_name="$1"
    local vram_gb=$(get_vram_allocation "$worker_name")
    
    if [ -z "$vram_gb" ]; then
        return 1
    fi
    
    if [ "$vram_gb" = "elastic" ]; then
        if [ "$worker_name" = "comfyui" ]; then
            vram_gb=$(calculate_comfyui_vram)
        fi
    fi
    
    export WORKER_VRAM_GB="$vram_gb"
    export WORKER_NAME="$worker_name"
    
    if [ "$vram_gb" != "elastic" ] && [ -n "$vram_gb" ] && [ "$vram_gb" != "null" ]; then
        export PYTORCH_ALLOC_CONF="max_split_size_mb:512"
        export PYTORCH_CUDA_ALLOC_CONF="max_split_size_mb:512"
        if command -v nvidia-smi >/dev/null 2>&1; then
            local total_vram=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | awk '{print $1/1024}')
            if [ -n "$total_vram" ] && [ "$total_vram" != "0" ]; then
                if command -v python3 >/dev/null 2>&1; then
                    export CUDA_MEMORY_FRACTION=$(python3 -c "print(round($vram_gb / $total_vram, 2))")
                elif command -v bc >/dev/null 2>&1; then
                    export CUDA_MEMORY_FRACTION=$(echo "scale=2; $vram_gb / $total_vram" | bc)
                else
                    export CUDA_MEMORY_FRACTION=$(awk "BEGIN {printf \"%.2f\", $vram_gb / $total_vram}")
                fi
            fi
        fi
    fi
    
    return 0
}

