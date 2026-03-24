#!/usr/bin/env python3
"""
setup.py for cli-anything-openproject

Install with: pip install -e .

Requires a running OpenProject instance (Docker recommended).
"""

from setuptools import setup, find_namespace_packages

setup(
    name="cli-anything-openproject",
    version="1.0.0",
    author="cli-anything contributors",
    author_email="",
    description=(
        "CLI harness for OpenProject — Project planning, personnel scheduling, "
        "and machine planning via REST API v3. "
        "Requires: OpenProject running at http://localhost:8090/"
    ),
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/cli-anything-openproject",
    packages=find_namespace_packages(include=["cli_anything.*"]),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Topic :: Office/Business :: Scheduling",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
    python_requires=">=3.10",
    install_requires=[
        "click>=8.0.0",
        "requests>=2.28.0",
        "prompt-toolkit>=3.0.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-cov>=4.0.0",
            "responses>=0.23.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "cli-anything-openproject=cli_anything.openproject.openproject_cli:cli",
        ],
    },
    include_package_data=True,
    zip_safe=False,
)
