#!/bin/bash
#
# Databricks Partner AI Dev-Kit Installer
# Installs skills for Claude Code and/or Cursor
#

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
SKILL_NAME="databricks-partner-ai-dev-kit"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Default options
GLOBAL_INSTALL=false
FORCE_INSTALL=false
TOOL=""  # empty means both

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --global|-g)
            GLOBAL_INSTALL=true
            shift
            ;;
        --force|-f)
            FORCE_INSTALL=true
            shift
            ;;
        --tool|-t)
            TOOL="$2"
            shift 2
            ;;
        --help|-h)
            echo "Usage: $0 [options]"
            echo ""
            echo "Options:"
            echo "  --global, -g    Install globally (user-level, all projects)"
            echo "  --force, -f     Force reinstall (overwrite existing)"
            echo "  --tool, -t      Install for specific tool only (cursor|claude)"
            echo "  --help, -h      Show this help message"
            echo ""
            echo "Examples:"
            echo "  $0                    # Install to current project for both tools"
            echo "  $0 --global           # Install globally for both tools"
            echo "  $0 --tool cursor      # Install for Cursor only"
            echo "  $0 --global --force   # Force global reinstall"
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[OK]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if source directories exist
check_source() {
    if [[ ! -d "$SCRIPT_DIR/skills" ]]; then
        log_error "skills/ directory not found in $SCRIPT_DIR"
        exit 1
    fi
    if [[ ! -d "$SCRIPT_DIR/rules" ]]; then
        log_error "rules/ directory not found in $SCRIPT_DIR"
        exit 1
    fi
}

# Install for Cursor
install_cursor() {
    local target_dir
    
    if [[ "$GLOBAL_INSTALL" == true ]]; then
        target_dir="$HOME/.cursor/rules/$SKILL_NAME"
    else
        target_dir="$(pwd)/.cursor/rules/$SKILL_NAME"
    fi
    
    log_info "Installing Cursor skills to: $target_dir"
    
    if [[ -d "$target_dir" ]]; then
        if [[ "$FORCE_INSTALL" == true ]]; then
            log_warn "Removing existing installation..."
            rm -rf "$target_dir"
        else
            log_warn "Directory already exists. Use --force to overwrite."
            return 0
        fi
    fi
    
    # Create parent directory
    mkdir -p "$(dirname "$target_dir")"
    
    # Copy files
    mkdir -p "$target_dir"
    cp -r "$SCRIPT_DIR/skills" "$target_dir/"
    cp -r "$SCRIPT_DIR/rules" "$target_dir/"
    cp "$SCRIPT_DIR/SKILL.md" "$target_dir/"
    cp "$SCRIPT_DIR/INDEX.md" "$target_dir/"
    cp "$SCRIPT_DIR/manifest.json" "$target_dir/"
    
    # Copy plugin manifest if it exists
    if [[ -f "$SCRIPT_DIR/.cursor-plugin/manifest.json" ]]; then
        mkdir -p "$target_dir/.cursor-plugin"
        cp "$SCRIPT_DIR/.cursor-plugin/manifest.json" "$target_dir/.cursor-plugin/"
    fi
    
    log_success "Cursor installation complete: $target_dir"
}

# Install for Claude Code
install_claude() {
    local target_dir="$HOME/.claude/skills/$SKILL_NAME"
    
    log_info "Installing Claude Code skills to: $target_dir"
    
    if [[ -d "$target_dir" ]]; then
        if [[ "$FORCE_INSTALL" == true ]]; then
            log_warn "Removing existing installation..."
            rm -rf "$target_dir"
        else
            log_warn "Directory already exists. Use --force to overwrite."
            return 0
        fi
    fi
    
    # Create parent directory
    mkdir -p "$(dirname "$target_dir")"
    
    # Copy files
    mkdir -p "$target_dir"
    cp -r "$SCRIPT_DIR/skills" "$target_dir/"
    cp -r "$SCRIPT_DIR/rules" "$target_dir/"
    cp "$SCRIPT_DIR/SKILL.md" "$target_dir/"
    cp "$SCRIPT_DIR/INDEX.md" "$target_dir/"
    cp "$SCRIPT_DIR/manifest.json" "$target_dir/"
    
    # Copy plugin manifest if it exists
    if [[ -f "$SCRIPT_DIR/.claude-plugin/manifest.json" ]]; then
        mkdir -p "$target_dir/.claude-plugin"
        cp "$SCRIPT_DIR/.claude-plugin/manifest.json" "$target_dir/.claude-plugin/"
    fi
    
    log_success "Claude Code installation complete: $target_dir"
}

# Main
main() {
    echo ""
    echo -e "${BLUE}============================================================${NC}"
    echo -e "${BLUE} Databricks Partner AI Dev-Kit Installer${NC}"
    echo -e "${BLUE}============================================================${NC}"
    echo ""
    
    check_source
    
    log_info "Source directory: $SCRIPT_DIR"
    log_info "Install mode: $([ "$GLOBAL_INSTALL" == true ] && echo "Global" || echo "Project")"
    log_info "Force install: $FORCE_INSTALL"
    echo ""
    
    case "$TOOL" in
        cursor)
            install_cursor
            ;;
        claude)
            install_claude
            ;;
        "")
            install_cursor
            install_claude
            ;;
        *)
            log_error "Unknown tool: $TOOL. Use 'cursor' or 'claude'."
            exit 1
            ;;
    esac
    
    echo ""
    echo -e "${GREEN}============================================================${NC}"
    echo -e "${GREEN} Installation Complete!${NC}"
    echo -e "${GREEN}============================================================${NC}"
    echo ""
    echo "Next steps:"
    echo "  1. Open your AI coding assistant (Claude Code or Cursor)"
    echo "  2. The skills will be automatically discovered"
    echo "  3. Ask: 'Help me add a Databricks connector to my project'"
    echo ""
}

main
