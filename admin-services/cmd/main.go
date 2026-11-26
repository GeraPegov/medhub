package main

import (
	"errors"
	"log/slog"
	"net/http"
	"new_prog/internal/config"
	"new_prog/internal/handler"
	"new_prog/internal/service"
	"new_prog/internal/storage/postgres"
	"new_prog/internal/storage/redis"
	"os"
)

func main() {
	mux := http.NewServeMux()
	logger := slog.New(
		slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{
			Level: slog.LevelInfo,
		}),
	)
	slog.SetDefault(logger)
	cfg, err := config.Load()
	if err != nil {
		panic(err)
	}
	service.GenerateKey(cfg)

	repository, err := postgres.StartPostgres(cfg)
	if err != nil {
		slog.Error(
			"failed to start postgres",
			"operation", "StartPostgres",
			"error", err,
		)
		os.Exit(1)
	}
	defer postgres.PostgresClose(repository)
	rdb := redis.GetRedis()
	defer redis.RedisClose(rdb)

	adminService := service.NewAdminService(repository)
	authService := service.NewAuthService(repository)
	statisticsService := service.NewStatisticsService(repository)
	moderationService := service.NewModerationService(repository)

	adminHandler := handler.NewAdminHandler(adminService)
	authHandler := handler.NewAuthHandler(authService, cfg.AdminRegistrationToken)
	statisticsHandler := handler.NewStatisticsHandler(statisticsService)
	moderationHandler := handler.NewModerationHandler(moderationService)

	limiterService := service.NewLimiterService(rdb)
	limiterHandler := handler.NewLimiterHandler(limiterService)

	mux.HandleFunc("POST /admin/register", authHandler.Register)
	mux.HandleFunc("POST /admin/login", authHandler.Login)
	mux.Handle("POST /limiter/{user_id}/articles", handler.RequireService(service.LimiterScope, http.HandlerFunc(limiterHandler.LimiterArticle)))
	mux.Handle("POST /limiter/{user_id}/{article_id}/comments", handler.RequireService(service.LimiterScope, http.HandlerFunc(limiterHandler.LimiterComment)))
	mux.Handle("GET /admin/users", handler.RequireAdmin(http.HandlerFunc(adminHandler.GetUsers)))
	mux.Handle("DELETE /admin/users/{id}", handler.RequireAdmin(http.HandlerFunc(adminHandler.DeleteUser)))
	mux.Handle("GET /admin/articles", handler.RequireAdmin(http.HandlerFunc(adminHandler.GetArticles)))
	mux.Handle("DELETE /admin/articles/{id}", handler.RequireAdmin(http.HandlerFunc(adminHandler.DeleteArticle)))
	mux.Handle("GET /admin/comments", handler.RequireAdmin(http.HandlerFunc(adminHandler.GetComments)))
	mux.Handle("DELETE /admin/comments/{id}", handler.RequireAdmin(http.HandlerFunc(adminHandler.DeleteComment)))
	mux.Handle("GET /admin/statistics", handler.RequireAdmin(http.HandlerFunc(statisticsHandler.Statistics)))
	mux.Handle("GET /admin/moderation/articles", handler.RequireAdmin(http.HandlerFunc(moderationHandler.List)))
	mux.Handle("GET /admin/moderation/articles/{id}", handler.RequireAdmin(http.HandlerFunc(moderationHandler.Get)))
	mux.Handle("PUT /admin/moderation/articles/{id}", handler.RequireAdmin(http.HandlerFunc(moderationHandler.Update)))
	mux.Handle("POST /admin/moderation/articles/{id}/publish", handler.RequireAdmin(http.HandlerFunc(moderationHandler.Publish)))
	mux.Handle("POST /admin/moderation/articles/{id}/reject", handler.RequireAdmin(http.HandlerFunc(moderationHandler.Reject)))

	address := os.Getenv("ADMIN_ADDR")
	if address == "" {
		address = ":8001"
	}
	slog.Info("admin service started", "address", address)
	if err := http.ListenAndServe(address, mux); err != nil && !errors.Is(err, http.ErrServerClosed) {
		slog.Error("admin service stopped unexpectedly", "address", address, "error", err)
		os.Exit(1)
	}
}
