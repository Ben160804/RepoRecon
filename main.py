from fastapi import FastAPI
from fastapi.responses import Response
from github import Github
from github import Auth
from pydantic import BaseModel
import requests
import os
import json

class RepoRequest(BaseModel):
    username: str
    repo: str


app = FastAPI()

# Using the access token
# auth = Auth.Token('«redacted:github_pat_…»')
# g = Github(auth=auth)

github_Baseurl = "https://api.github.com"
from dotenv import load_dotenv
load_dotenv()  # reads repo-intel/.env into process env

_GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
if not _GITHUB_TOKEN:
    raise RuntimeError(
        "GITHUB_TOKEN missing. Create repo-intel/.env with: GITHUB_TOKEN=your_pat"
    )

headers = {
    "Authorization": f"Bearer {_GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json",
}
SOURCE_EXTS = (
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".java", ".rs", ".cpp", ".c",
    ".rb", ".md", ".kt", ".swift", ".php", ".scala", ".sql", ".tf", ".vue",
    ".ipynb", ".html", ".css", ".sh", ".toml", ".yaml", ".yml", ".dart",
)


# directories that never hold source worth embedding
skip_dirs = (".git", "node_modules", "dist", "build", "venv", ".venv")


def _source_ext_for_path(path: str):
    """Derive the source-file extension by scanning back to the FIRST dot
    (os.path.splitext behaviour).  Returns lower-cased ext (with leading dot)
    or None when the path has no extension at all.
    """
    _, ext = os.path.splitext(path)
    return ext.lower() if ext else None


def get_repoFileTree(sha, repoName, owner):
    # TREE ONLY: list filtered source paths, do NOT fetch file contents.
    # Return a grouped dict ext -> [paths], sorted alphabetically per bucket.
    # contents -> Week 2 (chunk + embed). Write grouped dict to disk.
    params = {"recursive": "1"}
    try:
        tree_resp = requests.get(
            url=f"{github_Baseurl}/repos/{owner}/{repoName}/git/trees/{sha}",
            headers=headers,
            params=params,
        )
        tree_resp.raise_for_status()
        data = tree_resp.json()

        grouped = {}  # ext -> [path, ...]

        for entry in data["tree"]:
            if entry["type"] != "blob":          # skip folders
                continue
            path = entry["path"]
            if any(seg in skip_dirs for seg in path.split("/")):
                continue

            ext = _source_ext_for_path(path)
            # No extension -> no-dot file (README, Makefile) -> exclude.
            # Leading-dot file (.gitignore, .env) -> ext == whole filename,
            # never in SOURCE_EXTS -> exclude by the check below.
            if ext not in SOURCE_EXTS:
                continue

            grouped.setdefault(ext, []).append(path)

        # Sort each bucket alphabetically for deterministic output.
        for ext in grouped:
            grouped[ext].sort()

        # persist grouped dict to disk (source of truth)
        out_path = f"data/{owner}__{repoName}__tree.json"
        os.makedirs("data", exist_ok=True)
        with open(out_path, "w") as f:
            json.dump(grouped, f, indent=2)
        return grouped
    except requests.RequestException:
        raise


def retrieve_SHA(repo_name, owner):
    try:
        sha_resp = requests.get(
            url=f"{github_Baseurl}/repos/{owner}/{repo_name}/commits",
            headers=headers,
        )
        print(f"fetching commits for {owner}/{repo_name} got status_code {sha_resp.status_code}")
        sha_resp.raise_for_status()
        data = sha_resp.json()
        sha = data[0]["commit"]["tree"]["sha"]
        tree_url = data[0]["commit"]["tree"]["url"]
        return tree_url, sha
    except requests.RequestException:
        raise


def get_repos(username: str, page: int):
    params = {
        "type": "all",
        "page": page,
        "per_page": "100",
    }
    try:
        response = requests.get(
            url=f"{github_Baseurl}/users/{username}/repos",
            headers=headers,
            params=params,
        )
        response.raise_for_status()
        canPaginate = False

        data = response.json()
        link_val = response.headers.get("link")
        if link_val and "next" in link_val:
            canPaginate = True

        fetched = []
        for repo in data:
            fetched.append({
                "name": repo["name"],
                "owner": repo["owner"]["login"],
                "full_name": repo["full_name"],
                "fork": repo["fork"],
                "default_branch": repo["default_branch"],
            })

        return fetched, canPaginate
    except requests.RequestException:
        raise


@app.get("/{username}/")
def repos_route(username: str):
    canPaginate = True
    page = 1
    result = []  # TODO: design the result structure
    while canPaginate:
        repos, canNextPage = get_repos(username, page)
        for repo in repos:
            repo_name = repo["name"]
            repo_owner = repo["owner"]
            repo_fullname = repo["full_name"]
            repo_fork = repo["fork"]
            try:
                tree_url, sha = retrieve_SHA(repo_name, repo_owner)
                grouped = get_repoFileTree(sha, repo_name, repo_owner)
            except requests.HTTPError as e:
                result.append({
                    "name": repo_name,
                    "owner": repo_owner,
                    "full_name": repo_fullname,
                    "fork": repo_fork,
                    "error": str(e),
                })
                continue

            result.append({
                "name": repo_name,
                "owner": repo_owner,
                "full_name": repo_fullname,
                "fork": repo_fork,
                "tree": grouped,
            })
        if canNextPage:
            page += 1
            canPaginate = True
        else:
            canPaginate = False
    return result


@app.get("/favicon.ico")
async def favicon_route():
    return Response(status_code=204)



