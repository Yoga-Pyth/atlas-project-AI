import argparse


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="atlas",
        description="Atlas Copilot command-line application",
    )

    parser.add_argument(
        "--version",
        action="version",
        version="atlas 0.1.0",
    )

    parser.parse_args()


if __name__ == "__main__":
    main()
