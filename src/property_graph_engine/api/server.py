"""
FastAPI server for CPG System REST API.

This module provides REST endpoints for structural queries,
semantic search, and system statistics.
"""

import time
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from property_graph_engine.system import CPGSystem


# Request/Response Models
class StructuralQueryRequest(BaseModel):
    """Request model for structural queries."""

    query: str = Field(..., description="Query string in DSL syntax", min_length=1)

    class Config:
        schema_extra = {
            "example": {
                "query": 'MATCH (f:Function WHERE name = "main")',
            }
        }


class SemanticSearchRequest(BaseModel):
    """Request model for semantic search."""

    code_snippet: str = Field(
        ..., description="Code snippet or description to search for", min_length=1
    )
    top_k: int = Field(10, description="Number of results to return", ge=1, le=100)
    node_type: Optional[str] = Field(
        None, description="Optional node type filter (e.g., 'function')"
    )

    class Config:
        schema_extra = {
            "example": {
                "code_snippet": "function that validates user input",
                "top_k": 10,
            }
        }


class HybridSearchRequest(BaseModel):
    """Request model for hybrid search."""

    structural_query: str = Field(..., description="Structural query in DSL syntax")
    semantic_query: str = Field(..., description="Semantic search query")
    top_k: int = Field(10, description="Number of results to return", ge=1, le=100)
    structural_weight: float = Field(
        0.5, description="Weight for structural results", ge=0.0, le=1.0
    )

    class Config:
        schema_extra = {
            "example": {
                "structural_query": "MATCH (f:Function)",
                "semantic_query": "authentication logic",
                "top_k": 10,
                "structural_weight": 0.5,
            }
        }


class QueryResponse(BaseModel):
    """Response model for queries."""

    success: bool
    results: List[Dict[str, Any]]
    count: int
    query_time: float
    error: Optional[str] = None


class StatsResponse(BaseModel):
    """Response model for system statistics."""

    database: Dict[str, Any]
    queries: Dict[str, Any]
    ingestion: Dict[str, Any]
    cache: Dict[str, Any]


# Global system instance
_system: Optional[CPGSystem] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown."""
    # Startup
    global _system
    if _system is None:
        raise RuntimeError("CPGSystem not initialized. Call create_app with db_path.")
    yield
    # Shutdown
    if _system:
        _system.close()


def create_app(
    db_path: str,
    enable_semantic_search: bool = False,
    cache_size: int = 10000,
    enable_cors: bool = True,
) -> FastAPI:
    """
    Create and configure the FastAPI application.

    Args:
        db_path: Path to the CPG database
        enable_semantic_search: Whether to enable semantic search
        cache_size: Size of the database cache
        enable_cors: Whether to enable CORS middleware

    Returns:
        Configured FastAPI application
    """
    global _system

    # Initialize CPG System
    _system = CPGSystem(
        db_path=db_path,
        enable_semantic_search=enable_semantic_search,
        cache_size=cache_size,
    )

    # Create FastAPI app
    app = FastAPI(
        title="CPG Query API",
        description="REST API for querying Code Property Graphs",
        version="1.0.0",
        lifespan=lifespan,
    )

    # Add CORS middleware
    if enable_cors:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # Middleware for request timing
    @app.middleware("http")
    async def add_process_time_header(request: Request, call_next):
        start_time = time.time()
        response = await call_next(request)
        process_time = time.time() - start_time
        response.headers["X-Process-Time"] = str(process_time)
        return response

    # Health check endpoint
    @app.get("/health")
    async def health_check():
        """Health check endpoint."""
        return {"status": "healthy", "database": _system.db_path}

    # Structural query endpoint
    @app.post("/api/query", response_model=QueryResponse)
    async def execute_query(request: StructuralQueryRequest):
        """
        Execute a structural query against the CPG.

        The query should be in the DSL syntax, supporting:
        - MATCH patterns: `MATCH (f:Function WHERE name = "main")`
        - Edge patterns: `MATCH (a:Function)-[:calls]->(b:Function)`
        - Path queries: `FIND PATH FROM (a:Function) TO (b:Function)`

        Returns query results with metadata including execution time.
        """
        try:
            result = _system.query(request.query)
            return QueryResponse(
                success=result["success"],
                results=result.get("results", []),
                count=result.get("count", 0),
                query_time=result.get("query_time", 0.0),
                error=result.get("error"),
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    # Semantic search endpoint
    @app.post("/api/search")
    async def semantic_search(request: SemanticSearchRequest):
        """
        Perform semantic code search using embeddings.

        Searches for code similar to the provided snippet or description.
        Requires semantic search to be enabled when starting the server.

        Returns matching code with similarity scores.
        """
        try:
            if not _system.query_engine._semantic_enabled:
                raise HTTPException(
                    status_code=501,
                    detail="Semantic search is not enabled. Restart server with --enable-semantic flag.",
                )

            result = _system.semantic_search(
                request.code_snippet, top_k=request.top_k, node_type=request.node_type
            )

            return {
                "success": result["success"],
                "results": result.get("results", []),
                "count": result.get("count", 0),
                "error": result.get("error"),
            }
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    # Hybrid search endpoint
    @app.post("/api/hybrid")
    async def hybrid_search(request: HybridSearchRequest):
        """
        Perform hybrid search combining structural and semantic queries.

        Combines pattern matching with semantic similarity to find
        relevant code that matches both structural constraints and
        semantic intent.

        Requires semantic search to be enabled.
        """
        try:
            if not _system.query_engine._semantic_enabled:
                raise HTTPException(
                    status_code=501,
                    detail="Semantic search is not enabled. Restart server with --enable-semantic flag.",
                )

            result = _system.hybrid_search(
                request.structural_query,
                request.semantic_query,
                top_k=request.top_k,
                structural_weight=request.structural_weight,
            )

            return {
                "success": result["success"],
                "results": result.get("results", []),
                "count": result.get("count", 0),
            }
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    # Statistics endpoint
    @app.get("/api/stats", response_model=StatsResponse)
    async def get_statistics():
        """
        Get comprehensive system statistics.

        Returns:
        - Database statistics (node/edge counts by type)
        - Query performance metrics (total queries, average time)
        - Cache statistics (hit rate)
        - Ingestion metrics
        """
        try:
            stats = _system.get_statistics()
            return StatsResponse(**stats)
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    # Reset metrics endpoint
    @app.post("/api/reset-metrics")
    async def reset_metrics():
        """
        Reset all performance metrics.

        This endpoint resets query counters, timing statistics,
        and cache metrics. Does not affect the database content.
        """
        try:
            _system.reset_metrics()
            return {"success": True, "message": "Metrics reset successfully"}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    return app


# For running with uvicorn directly
def main():
    """Main entry point for running the server."""
    import argparse

    parser = argparse.ArgumentParser(description="CPG Query API Server")
    parser.add_argument("--db", required=True, help="Path to CPG database")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind to")
    parser.add_argument(
        "--enable-semantic", action="store_true", help="Enable semantic search"
    )
    parser.add_argument(
        "--cache-size", type=int, default=10000, help="Database cache size"
    )
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload")

    args = parser.parse_args()

    # Create app
    app = create_app(
        db_path=args.db,
        enable_semantic_search=args.enable_semantic,
        cache_size=args.cache_size,
    )

    # Run with uvicorn
    import uvicorn

    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
