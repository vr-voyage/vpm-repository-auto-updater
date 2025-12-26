#!/usr/bin/env python3
import json
import os
import sys
import zipfile
import io
import requests
from typing import Dict, List, Any

class RepositoryData:
    def __init__(self):
        self.type = "RepositoryData"
        self.version = 1
        self.repositories = {}
        self.cached = {}
        self.github_token = ""
    
    def to_dict(self):
        return {
            "type": self.type,
            "version": self.version,
            "repositories": self.repositories,
            "cached": self.cached,
            "github_token": self.github_token
        }
    
    @classmethod
    def from_dict(cls, data):
        obj = cls()
        obj.type = data.get("type", "RepositoryData")
        obj.version = data.get("version", 1)
        obj.repositories = data.get("repositories", {})
        obj.cached = data.get("cached", [])
        obj.github_token = data.get("github_token", "")
        return obj

class VPMRepository:
    def __init__(self):
        self.name = ""
        self.id = ""
        self.url = ""
        self.author = ""
        self.packages = {}
    
    def to_dict(self):
        return {
            "name": self.name,
            "id": self.id,
            "url": self.url,
            "author": self.author,
            "packages": self.packages
        }
    
    @classmethod
    def from_dict(cls, data):
        obj = cls()
        obj.name = data.get("name", "")
        obj.id = data.get("id", "")
        obj.url = data.get("url", "")
        obj.author = data.get("author", "")
        obj.packages = data.get("packages", {})
        return obj

DATA_FILE = ".repositories_data"

def load_or_create_data() -> RepositoryData:
    """Load RepositoryData from file or create new one"""
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r') as f:
                data = json.load(f)
                if data.get("type") == "RepositoryData":
                    return RepositoryData.from_dict(data)
        except (json.JSONDecodeError, IOError):
            pass
    
    # Create new RepositoryData
    repo_data = RepositoryData()
    save_data(repo_data)
    return repo_data

def save_data(repo_data: RepositoryData):
    """Save RepositoryData to file"""
    with open(DATA_FILE, 'w') as f:
        json.dump(repo_data.to_dict(), f, indent=2)

def set_token(repo_data: RepositoryData, token: str):
    """Set GitHub token"""
    repo_data.github_token = token
    save_data(repo_data)
    print(f"GitHub token set successfully")

def create_repository(name: str):
    """Create a new VPM repository JSON file"""
    filename = f"{name}.json"
    if os.path.exists(filename):
        print(f"Error: Repository file '{filename}' already exists")
        return
    
    vpm_repo = VPMRepository()
    with open(filename, 'w') as f:
        json.dump(vpm_repo.to_dict(), f, indent=2)
    print(f"Created repository file: {filename}")

def add_repository(repo_data: RepositoryData, name: str, link: str):
    """Add a link to a repository"""
    filename = f"{name}.json"
    if not os.path.exists(filename):
        print(f"Error: No repository named '{name}' exists")
        return
    
    if name not in repo_data.repositories:
        repo_data.repositories[name] = []
    
    if link not in repo_data.repositories[name]:
        repo_data.repositories[name].append(link)
        save_data(repo_data)
        print(f"Added link '{link}' to repository '{name}'")
    else:
        print(f"Link '{link}' already exists in repository '{name}'")

def get_github_releases(url: str, token: str) -> List[Dict]:
    """Fetch releases from GitHub API"""
    # Extract owner and repo from GitHub URL
    # Format: https://github.com/owner/repo
    parts = url.rstrip('/').split('/')
    if len(parts) < 5 or 'github.com' not in url:
        print(f"Warning: Invalid GitHub URL format: {url}")
        return []
    
    owner = parts[-2]
    repo = parts[-1]
    
    api_url = f"https://api.github.com/repos/{owner}/{repo}/releases"
    headers = {}
    if token:
        headers['Authorization'] = f"token {token}"
    
    try:
        response = requests.get(api_url, headers=headers)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        print(f"Error fetching releases from {url}: {e}")
        return []

def download_and_extract_package_json(zip_url: str, token: str) -> Dict | None:
    """Download zip file and extract package.json"""
    headers = {}
    if token:
        headers['Authorization'] = f"token {token}"
    
    try:
        response = requests.get(zip_url, headers=headers, stream=True)
        response.raise_for_status()
        
        # Load zip file from memory
        zip_data = io.BytesIO(response.content)
        with zipfile.ZipFile(zip_data, 'r') as zip_ref:
            # Look for package.json in the zip file
            for file_info in zip_ref.filelist:
                if file_info.filename.endswith('package.json'):
                    with zip_ref.open(file_info) as package_file:
                        try:
                            package_data = json.load(package_file)
                            if 'name' in package_data and 'version' in package_data:
                                return package_data
                        except json.JSONDecodeError:
                            continue
        return None
    except Exception as e:
        print(f"Error processing {zip_url}: {e}")
        return None

def update_repositories(repo_data: RepositoryData):
    """Update all repositories by scanning releases"""
    # Scan all JSON files in current directory
    for filename in os.listdir('.'):
        if not filename.endswith('.json'):
            continue
        
        print(f"Parsing {filename}")

        try:
            with open(filename, 'r') as f:
                data = json.load(f)
                
            # Check if it's a VPMRepository
            if not all(key in data for key in ['name', 'id', 'url', 'author', 'packages']):
                continue
            
            vpm_repo = VPMRepository.from_dict(data)
            
            id = vpm_repo.id
            # Check if this repository has associated GitHub links
            if id not in repo_data.repositories:
                continue
            
            print(f"\nProcessing repository: {id}")
            
            # Process each GitHub URL
            for github_url in repo_data.repositories[id]:
                print(f"  Fetching releases from: {github_url}")
                repo_name = github_url.split('/')[-1]
                if not repo_name:
                    print(f"  Could not guess the repository name from: {github_url}")
                    continue
                
                repo_name = repo_name.replace(".git", "")

                releases = get_github_releases(github_url, repo_data.github_token)
                
                for release in releases:
                    tag_name = release.get("tag_name")
                    if not tag_name:
                        print("  No tag_name")
                        continue
                    
                    assets = release.get("assets")
                    if not assets:
                        print(f"  No assets associated to {tag_name}")
                        continue
                    
                    for asset in assets:
                        # Get zip_url
                        zip_url = asset.get('browser_download_url')
                        if not zip_url:
                            continue
                        
                        if not zip_url.endswith(f"{repo_name}-{tag_name}.zip"):
                            print(f"  Skipping {zip_url} as it doesn't end with {repo_name}-{tag_name}.zip")
                            continue

                        # Skip if already cached
                        if not zip_url in repo_data.cached:                        
                            print(f"    Processing release: {tag_name}")
                            
                            # Download and extract package.json
                            package_data = download_and_extract_package_json(
                                zip_url, 
                                repo_data.github_token
                            )
                            if package_data:
                                repo_data.cached[zip_url] = package_data
                        else:
                            package_data = repo_data.cached[zip_url]

                        if not package_data:
                            continue

                        pkg_name = package_data['name']
                        pkg_version = package_data['version']
                        package_data["url"] = zip_url
                        
                        # Create nested structure if needed
                        if pkg_name not in vpm_repo.packages:
                            vpm_repo.packages[pkg_name] = {}
                        if "versions" not in vpm_repo.packages[pkg_name]:
                            vpm_repo.packages[pkg_name]["versions"] = {}

                        vpm_repo.packages[pkg_name]["versions"][pkg_version] = package_data
                        print(f"      Added package: {pkg_name} v{pkg_version}")

            
            # Save updated repository
            with open(filename, 'w') as f:
                json.dump(vpm_repo.to_dict(), f, indent=2)
            print(f"  Saved updates to {filename}")
        
        except (json.JSONDecodeError, IOError) as e:
            print(f"Warning: Could not process {filename}: {e}")
            continue
    
    # Save updated cache
    save_data(repo_data)
    print("\nUpdate complete!")

def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python script.py set token <token_string>")
        print("  python script.py create <repository_name>")
        print("  python script.py add <repository_name> <link>")
        print("  python script.py update")
        sys.exit(1)
    
    # Load repository data
    repo_data = load_or_create_data()
    
    command = sys.argv[1]
    
    if command == "set" and len(sys.argv) >= 4 and sys.argv[2] == "token":
        set_token(repo_data, sys.argv[3])
    
    elif command == "create" and len(sys.argv) >= 3:
        create_repository(sys.argv[2])
    
    elif command == "add" and len(sys.argv) >= 4:
        add_repository(repo_data, sys.argv[2], sys.argv[3])
    
    elif command == "update":
        update_repositories(repo_data)
    
    else:
        print("Invalid command or arguments")
        sys.exit(1)

if __name__ == "__main__":
    main()
