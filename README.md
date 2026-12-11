# Flask Blog with Admin Portal

A simple blog: public pages for readers, plus a password-protected portal to write, edit, draft and delete posts. Posts are stored in SQLite (`data/blog.db`, created automatically).

## Pages
| URL | What it is |
|---|---|
| `/` | All published posts, with search |
| `/post/<slug>` | One post |
| `/tag/<tag>` | Posts with a tag |
| `/about` | About page |
| `/admin/login` | Log in to the blogging portal |
| `/admin` | Dashboard: list, edit, delete posts |
| `/admin/new` | Write a new post |
| `/health` | Health check |

## Settings (environment variables)
| Variable | Default | Change it? |
|---|---|---|
| `ADMIN_USERNAME` | `admin` | Optional |
| `ADMIN_PASSWORD` | `admin123` | **Yes, always** |
| `SECRET_KEY` | `change-this-secret-key` | **Yes, always** |
| `BLOG_NAME` | `Srikanth's DevOps Blog` | Optional |
| `DB_PATH` | `data/blog.db` | Optional |
| `PORT` | `5000` | Optional (python app.py only) |

## Run locally
```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
ADMIN_PASSWORD='MyStrongPass!' SECRET_KEY="$(openssl rand -hex 32)" python app.py
```
Open http://localhost:5000, then go to /admin/login.

## Run with Docker (server)
```bash
docker build -t blog .
docker run -d --name blog -p 5000:8000 --restart unless-stopped \
  -e ADMIN_PASSWORD='MyStrongPass!' \
  -e SECRET_KEY="$(openssl rand -hex 32)" \
  -v blog_data:/app/data \
  blog
```
The `-v blog_data:/app/data` volume keeps your posts when the container is rebuilt.
