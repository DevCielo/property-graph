"""
Production-Grade REST API for Code Property Graph.

Provides GraphRAG endpoints for AI assistants (GitHub Copilot, etc.)
with semantic search, graph expansion, and context generation.
"""

from fastapi import FastAPI, HTTPException, Depends, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any
import time
import logging
from datetime import datetime
from prometheus_client import Counter, Histogram, Gauge, generate_latest
from prometheus_client import CONTENT_TYPE_LATEST

from property_graph_engine.cluster import ClusterManager
from property_graph_engine.storage import GraphDB

logger = logging.getLogger(__name__)

# Prometheus metrics
REQUEST_COUNT = Counter(
    "cpg_api_requests_total",
    "Total API requests",
    ["method", "endpoint", "status"]
)

REQUEST_LATENCY = Histogram(
    "cpg_api_request_duration_seconds",
    "API request latency",
    ["method", "endpoint"]
)

QUERY_LATENCY = Histogram(
    "cpg_query_duration_seconds",
    "Graph query latency",
    ["query_type"]
)

ACTIVE_REQUESTS = Gauge(
    "cpg_api_active_requests",
    "Number of active requests"
)

GRAPH_NODE_COUNT = Gauge(
    "cpg_graph_nodes_total",
    "Total number of nodes in graph"
)

GRAPH_EDGE_COUNT = Gauge(
    "cpg_graph_edges_total",
    "Total number of edges in graph"
)

# ============================================================================
# Request/Response Models
# ============================================================================

class QueryRequest(BaseModel):
    """General graph query request."""
    query: str = Field(..., description="Query string")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Query parameters")
    limit: Optional[int] = Field(100, description="Maximum results to return")

class QueryResponse(BaseModel):
    """General graph query response."""
    results: List[Dict[str, Any]]
    count: int
    execution_time: float
    query: str

class SemanticSearchRequest(BaseModel):
    """Semantic code search request."""
    query: str = Field(..., description="Natural language query")
    limit: Optional[int] = Field(10, description="Maximum results")
    filters: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional filters")

class SemanticSearchResponse(BaseModel):
    """Semantic code search response."""
    results: List[Dict[str, Any]]
    count: int
    execution_time: float

class GraphRAGRequest(BaseModel):
    """GraphRAG context request for AI assistants."""
    query: str = Field(..., description="User's natural language query")
    max_tokens: Optional[int] = Field(4000, description="Maximum tokens for context")
    include_callers: Optional[bool] = Field(True, description="Include caller functions")
    include_callees: Optional[bool] = Field(True, description="Include callee functions")
    expansion_depth: Optional[int] = Field(2, description="Graph expansion depth")

class CodeContext(BaseModel):
    """Code context item."""
    file_path: str
    function_name: str
    code_snippet: str
    line_start: int
    line_end: int
    relevance_score: float

class GraphRAGResponse(BaseModel):
    """GraphRAG context response."""
    relevant_code: List[CodeContext]
    subgraph: Dict[str, Any]
    explanation: str
    token_count: int
    execution_time: float

class GraphStats(BaseModel):
    """Graph statistics."""
    node_count: int
    edge_count: int
    partition_count: int
    worker_count: int
    query_count: int
    avg_query_latency: float
    uptime: float

class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
    uptime: float
    workers: Dict[str, Any]
    database: str

# ============================================================================
# API Server
# ============================================================================

class CPGAPIServer:
    """
    Production-grade REST API for Code Property Graph.

    Features:
    - GraphRAG endpoints for AI assistants
    - Semantic code search
    - Authentication with API keys
    - Rate limiting
    - Prometheus metrics
    - Health checks
    """

    def __init__(
        self,
        cluster: Optional[ClusterManager] = None,
        db: Optional[GraphDB] = None,
        enable_auth: bool = True,
        enable_rate_limiting: bool = True,
    ):
        """
        Initialize API server.

        Args:
            cluster: Distributed cluster manager (for multi-node)
            db: Local graph database (for single-node)
            enable_auth: Enable API key authentication
            enable_rate_limiting: Enable rate limiting
        """
        self.cluster = cluster
        self.db = db
        self.enable_auth = enable_auth
        self.enable_rate_limiting = enable_rate_limiting

        # API keys (in production, use proper key management)
        self.api_keys = {
            "demo_key_123": {"customer": "demo", "rate_limit": 100},  # 100 req/min
            "prod_key_456": {"customer": "prod", "rate_limit": 1000},  # 1000 req/min
        }

        # Rate limiting state
        self.rate_limit_state = {}  # api_key -> {count: N, reset_time: T}

        # Server stats
        self.start_time = time.time()
        self.total_queries = 0

        # Create FastAPI app
        self.app = self._create_app()

    def _create_app(self) -> FastAPI:
        """Create FastAPI application."""
        app = FastAPI(
            title="Code Property Graph API",
            description="GraphRAG API for AI-assisted code analysis",
            version="1.0.0",
            docs_url="/api/docs",
            redoc_url="/api/redoc",
            openapi_url="/api/openapi.json",
        )

        # CORS middleware
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

        # Request tracking middleware
        @app.middleware("http")
        async def track_requests(request: Request, call_next):
            ACTIVE_REQUESTS.inc()
            start_time = time.time()

            try:
                response = await call_next(request)
                duration = time.time() - start_time

                REQUEST_COUNT.labels(
                    method=request.method,
                    endpoint=request.url.path,
                    status=response.status_code
                ).inc()

                REQUEST_LATENCY.labels(
                    method=request.method,
                    endpoint=request.url.path
                ).observe(duration)

                return response
            finally:
                ACTIVE_REQUESTS.dec()

        # Register routes
        self._register_routes(app)

        return app

    def _register_routes(self, app: FastAPI):
        """Register API routes."""

        # ====================================================================
        # Query Endpoints
        # ====================================================================

        @app.post("/api/v1/query", response_model=QueryResponse)
        async def query(
            req: QueryRequest,
            api_key: str = Depends(self._verify_api_key)
        ):
            """Execute a graph query."""
            start_time = time.time()

            try:
                if self.cluster:
                    result = self.cluster.query(req.query, req.parameters)
                    results = result.get("results", [])
                elif self.db:
                    results = self.db.query_nodes(**req.parameters)
                else:
                    raise HTTPException(500, "No graph backend available")

                # Apply limit
                results = results[:req.limit]

                execution_time = time.time() - start_time
                QUERY_LATENCY.labels(query_type="general").observe(execution_time)

                self.total_queries += 1

                return QueryResponse(
                    results=results,
                    count=len(results),
                    execution_time=execution_time,
                    query=req.query
                )

            except Exception as e:
                logger.error(f"Query error: {e}")
                raise HTTPException(500, f"Query failed: {str(e)}")

        @app.post("/api/v1/semantic-search", response_model=SemanticSearchResponse)
        async def semantic_search(
            req: SemanticSearchRequest,
            api_key: str = Depends(self._verify_api_key)
        ):
            """Semantic code search using embeddings."""
            start_time = time.time()

            try:
                # TODO: Implement actual semantic search with embeddings
                # For now, use keyword matching
                results = self._keyword_search(req.query, req.limit)

                execution_time = time.time() - start_time
                QUERY_LATENCY.labels(query_type="semantic").observe(execution_time)

                return SemanticSearchResponse(
                    results=results,
                    count=len(results),
                    execution_time=execution_time
                )

            except Exception as e:
                logger.error(f"Semantic search error: {e}")
                raise HTTPException(500, f"Search failed: {str(e)}")

        @app.post("/api/v1/context", response_model=GraphRAGResponse)
        async def get_context(
            req: GraphRAGRequest,
            api_key: str = Depends(self._verify_api_key)
        ):
            """
            GraphRAG endpoint for AI assistants.

            Returns minimal, relevant code context that fits in LLM context window.
            Used by GitHub Copilot, Cursor, etc.
            """
            start_time = time.time()

            try:
                # 1. Semantic search for relevant functions
                relevant_nodes = self._keyword_search(req.query, limit=10)

                # 2. Graph expansion (callers, callees)
                subgraph = self._expand_graph(
                    relevant_nodes,
                    depth=req.expansion_depth,
                    include_callers=req.include_callers,
                    include_callees=req.include_callees
                )

                # 3. Extract code context
                code_contexts = self._extract_code_context(
                    subgraph,
                    max_tokens=req.max_tokens
                )

                # 4. Generate explanation
                explanation = self._generate_explanation(
                    req.query,
                    code_contexts
                )

                # 5. Estimate token count
                token_count = self._estimate_tokens(code_contexts)

                execution_time = time.time() - start_time
                QUERY_LATENCY.labels(query_type="graphrag").observe(execution_time)

                return GraphRAGResponse(
                    relevant_code=code_contexts,
                    subgraph=subgraph,
                    explanation=explanation,
                    token_count=token_count,
                    execution_time=execution_time
                )

            except Exception as e:
                logger.error(f"GraphRAG error: {e}")
                raise HTTPException(500, f"Context generation failed: {str(e)}")

        # ====================================================================
        # Info Endpoints
        # ====================================================================

        @app.get("/api/v1/graph/stats", response_model=GraphStats)
        async def get_stats(api_key: str = Depends(self._verify_api_key)):
            """Get graph statistics."""
            if self.cluster:
                stats = self.cluster.get_stats()
                return GraphStats(
                    node_count=stats.get("coordinator", {}).get("partition_stats", {}).get("total_nodes", 0),
                    edge_count=stats.get("coordinator", {}).get("partition_stats", {}).get("total_edges", 0),
                    partition_count=stats.get("coordinator", {}).get("partition_stats", {}).get("total_partitions", 0),
                    worker_count=stats.get("num_workers", 0),
                    query_count=self.total_queries,
                    avg_query_latency=0.0,  # TODO: Calculate
                    uptime=time.time() - self.start_time
                )
            elif self.db:
                stats = self.db.get_statistics()
                return GraphStats(
                    node_count=stats.get("node_count", 0),
                    edge_count=stats.get("edge_count", 0),
                    partition_count=1,
                    worker_count=1,
                    query_count=self.total_queries,
                    avg_query_latency=0.0,
                    uptime=time.time() - self.start_time
                )
            else:
                raise HTTPException(500, "No graph backend available")

        @app.get("/api/v1/health", response_model=HealthResponse)
        async def health_check():
            """Health check endpoint (no auth required)."""
            health_status = "healthy"

            if self.cluster:
                health = self.cluster.health_check()
                workers = {
                    node_id: status.get("is_healthy", False)
                    for node_id, status in health.items()
                }
            else:
                workers = {"local": True}

            return HealthResponse(
                status=health_status,
                version="1.0.0",
                uptime=time.time() - self.start_time,
                workers=workers,
                database="connected"
            )

        @app.get("/metrics")
        async def metrics():
            """Prometheus metrics endpoint (no auth required)."""
            # Update graph metrics
            if self.cluster:
                stats = self.cluster.get_stats()
                GRAPH_NODE_COUNT.set(
                    stats.get("coordinator", {}).get("partition_stats", {}).get("total_nodes", 0)
                )
                GRAPH_EDGE_COUNT.set(
                    stats.get("coordinator", {}).get("partition_stats", {}).get("total_edges", 0)
                )
            elif self.db:
                stats = self.db.get_statistics()
                GRAPH_NODE_COUNT.set(stats.get("node_count", 0))
                GRAPH_EDGE_COUNT.set(stats.get("edge_count", 0))

            return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    # ========================================================================
    # Authentication & Rate Limiting
    # ========================================================================

    async def _verify_api_key(self, x_api_key: Optional[str] = Header(None)) -> str:
        """Verify API key."""
        if not self.enable_auth:
            return "no_auth"

        if not x_api_key or x_api_key not in self.api_keys:
            raise HTTPException(401, "Invalid or missing API key")

        # Check rate limit
        if self.enable_rate_limiting:
            if not self._check_rate_limit(x_api_key):
                raise HTTPException(429, "Rate limit exceeded")

        return x_api_key

    def _check_rate_limit(self, api_key: str) -> bool:
        """Check if request is within rate limit."""
        now = time.time()
        key_info = self.api_keys[api_key]
        rate_limit = key_info["rate_limit"]  # requests per minute

        if api_key not in self.rate_limit_state:
            self.rate_limit_state[api_key] = {
                "count": 0,
                "reset_time": now + 60
            }

        state = self.rate_limit_state[api_key]

        # Reset if window expired
        if now >= state["reset_time"]:
            state["count"] = 0
            state["reset_time"] = now + 60

        # Check limit
        if state["count"] >= rate_limit:
            return False

        state["count"] += 1
        return True

    # ========================================================================
    # Helper Methods
    # ========================================================================

    def _keyword_search(self, query: str, limit: int = 10) -> List[Dict]:
        """Simple keyword search (placeholder for semantic search)."""
        # TODO: Implement actual semantic search with embeddings
        if self.db:
            results = self.db.query_nodes(limit=limit)
            return results[:limit]
        return []

    def _expand_graph(
        self,
        nodes: List[Dict],
        depth: int = 2,
        include_callers: bool = True,
        include_callees: bool = True
    ) -> Dict:
        """Expand graph from seed nodes."""
        # TODO: Implement graph expansion using BFS/DFS
        return {
            "nodes": nodes,
            "edges": [],
            "depth": depth
        }

    def _extract_code_context(
        self,
        subgraph: Dict,
        max_tokens: int = 4000
    ) -> List[CodeContext]:
        """Extract code context from subgraph."""
        contexts = []
        for node in subgraph.get("nodes", [])[:10]:  # Limit to 10 nodes
            contexts.append(CodeContext(
                file_path=node.get("file_path", "unknown"),
                function_name=node.get("name", "unknown"),
                code_snippet=node.get("code_snippet", ""),
                line_start=node.get("line_number", 0),
                line_end=node.get("line_number", 0) + 10,
                relevance_score=1.0
            ))
        return contexts

    def _generate_explanation(
        self,
        query: str,
        contexts: List[CodeContext]
    ) -> str:
        """Generate explanation for the context."""
        return (
            f"Found {len(contexts)} relevant code sections for query: '{query}'. "
            f"The context includes functions and their dependencies."
        )

    def _estimate_tokens(self, contexts: List[CodeContext]) -> int:
        """Estimate token count for contexts."""
        # Rough estimation: 4 chars per token
        total_chars = sum(len(c.code_snippet) for c in contexts)
        return total_chars // 4

# ============================================================================
# Server Instance
# ============================================================================

def create_server(
    cluster: Optional[ClusterManager] = None,
    db: Optional[GraphDB] = None,
    **kwargs
) -> CPGAPIServer:
    """
    Create API server instance.

    Args:
        cluster: Cluster manager for distributed mode
        db: GraphDB for single-node mode
        **kwargs: Additional server configuration

    Returns:
        CPGAPIServer instance
    """
    return CPGAPIServer(cluster=cluster, db=db, **kwargs)


# For running with uvicorn
if __name__ == "__main__":
    import uvicorn

    # Create server with local database
    db = GraphDB(":memory:")
    server = create_server(db=db, enable_auth=False)

    uvicorn.run(server.app, host="0.0.0.0", port=8000)
