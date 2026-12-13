"""Development server entry point for Atlas Copilot."""

import uvicorn


def main() -> None:
    uvicorn.run(
        "atlas_project_ai.api.main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )


if __name__ == "__main__":
    main()
