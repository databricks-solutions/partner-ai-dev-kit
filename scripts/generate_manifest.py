#!/usr/bin/env python3
"""
Generate manifest.json from skills directory.

Usage:
    python scripts/generate_manifest.py           # Generate manifest
    python scripts/generate_manifest.py validate  # Validate manifest is up-to-date
"""

import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
SKILLS_DIR = REPO_ROOT / "skills"
MANIFEST_PATH = REPO_ROOT / "manifest.json"


def extract_frontmatter(content: str) -> dict:
    """Extract YAML frontmatter from markdown content."""
    frontmatter = {}
    
    # Match YAML frontmatter between --- markers
    match = re.match(r'^---\s*\n(.*?)\n---\s*\n', content, re.DOTALL)
    if match:
        yaml_content = match.group(1)
        for line in yaml_content.strip().split('\n'):
            if ':' in line:
                key, value = line.split(':', 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                frontmatter[key] = value
    
    return frontmatter


def scan_skills() -> list:
    """Scan skills directory and extract metadata from each SKILL.md."""
    skills = []
    
    if not SKILLS_DIR.exists():
        print(f"Warning: Skills directory not found: {SKILLS_DIR}")
        return skills
    
    for skill_dir in sorted(SKILLS_DIR.iterdir()):
        if not skill_dir.is_dir():
            continue
        
        skill_file = skill_dir / "SKILL.md"
        if not skill_file.exists():
            print(f"Warning: No SKILL.md in {skill_dir.name}")
            continue
        
        content = skill_file.read_text(encoding='utf-8')
        frontmatter = extract_frontmatter(content)
        
        skill_entry = {
            "name": frontmatter.get("name", skill_dir.name),
            "path": f"skills/{skill_dir.name}/SKILL.md",
            "description": frontmatter.get("description", ""),
        }
        
        skills.append(skill_entry)
    
    return skills


def generate_manifest() -> dict:
    """Generate the complete manifest."""
    skills = scan_skills()
    
    manifest = {
        "name": "databricks-partner-ai-dev-kit",
        "version": "1.0.0",
        "description": "PWAF-compliant Databricks partner integration skills for AI coding assistants — part of the Databricks Partner AI Dev-Kit",
        "repository": "https://github.com/databricks-solutions/partner-ai-dev-kit",
        "skills_count": len(skills),
        "skills": skills,
    }
    
    return manifest


def write_manifest(manifest: dict) -> None:
    """Write manifest to file."""
    with open(MANIFEST_PATH, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)
        f.write('\n')
    print(f"Generated {MANIFEST_PATH} with {manifest['skills_count']} skills")


def validate_manifest() -> bool:
    """Validate that the existing manifest matches what would be generated."""
    if not MANIFEST_PATH.exists():
        print(f"Error: Manifest not found: {MANIFEST_PATH}")
        return False
    
    with open(MANIFEST_PATH, 'r', encoding='utf-8') as f:
        existing = json.load(f)
    
    generated = generate_manifest()
    
    # Compare skills lists (ignore version which might differ)
    existing_skills = sorted(existing.get("skills", []), key=lambda x: x["path"])
    generated_skills = sorted(generated.get("skills", []), key=lambda x: x["path"])
    
    if existing_skills != generated_skills:
        print("Error: Manifest is out of date. Run 'python scripts/generate_manifest.py' to update.")
        print(f"  Existing skills: {len(existing_skills)}")
        print(f"  Generated skills: {len(generated_skills)}")
        return False
    
    print(f"Manifest is up to date with {len(existing_skills)} skills")
    return True


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "validate":
        success = validate_manifest()
        sys.exit(0 if success else 1)
    else:
        manifest = generate_manifest()
        write_manifest(manifest)


if __name__ == "__main__":
    main()
