package handler

import (
	"context"
	"crypto/subtle"
	"encoding/json"
	"errors"
	"net/http"
	"new_prog/internal/domain"
	"new_prog/internal/service"
	"strings"
)

// RegistrationTokenHeader — заголовок с одноразовым токеном регистрации администратора.
const RegistrationTokenHeader = "X-Admin-Registration-Token"

type AuthService interface {
	Register(context.Context, domain.Admin) error
	Login(context.Context, domain.Admin) (string, error)
}

type AuthHandler struct {
	service           AuthService
	registrationToken string
}

// NewAuthHandler создаёт обработчик аутентификации. Если registrationToken пуст,
// регистрация администратора через HTTP отключена.
func NewAuthHandler(service AuthService, registrationToken string) *AuthHandler {
	return &AuthHandler{
		service:           service,
		registrationToken: registrationToken,
	}
}

func bearerClaims(r *http.Request) (*domain.Claims, bool) {
	parts := strings.SplitN(r.Header.Get("Authorization"), " ", 2)
	if len(parts) != 2 || parts[0] != "Bearer" {
		return nil, false
	}
	claims, err := service.ValidateToken(parts[1])
	if err != nil {
		return nil, false
	}
	return claims, true
}

func RequireAdmin(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		claims, ok := bearerClaims(r)
		if !ok || claims.UserID <= 0 || claims.Scope != "" {
			responseError(
				w,
				http.StatusUnauthorized,
				"invalid or expired token",
			)
			return
		}

		next.ServeHTTP(w, r)
	})
}

// RequireService пропускает только сервисные токены с указанным scope.
func RequireService(scope string, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		claims, ok := bearerClaims(r)
		if !ok || claims.Scope != scope {
			responseError(
				w,
				http.StatusUnauthorized,
				"invalid or expired service token",
			)
			return
		}

		next.ServeHTTP(w, r)
	})
}

func (h *AuthHandler) Register(w http.ResponseWriter, r *http.Request) {
	if h.registrationToken == "" {
		responseError(w, http.StatusForbidden, "admin registration is disabled")
		return
	}
	provided := r.Header.Get(RegistrationTokenHeader)
	if subtle.ConstantTimeCompare([]byte(provided), []byte(h.registrationToken)) != 1 {
		responseError(w, http.StatusUnauthorized, "invalid registration token")
		return
	}

	ctx := r.Context()
	var NewAdmin domain.Admin

	if err := json.NewDecoder(r.Body).Decode(&NewAdmin); err != nil {
		responseError(w, http.StatusBadRequest, "invalid request body")
		return
	}
	err := h.service.Register(ctx, NewAdmin)
	if err != nil {
		switch {
		case errors.Is(err, domain.ErrAdminAlreadyExists):
			responseError(w, http.StatusConflict, err.Error())
		default:
			responseError(w, http.StatusInternalServerError, "internal server error")
		}
		return
	}
	writeJSON(w, http.StatusCreated, map[string]string{
		"message": "admin created"})
}

func (h *AuthHandler) Login(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	var admin domain.Admin

	if err := json.NewDecoder(r.Body).Decode(&admin); err != nil {
		responseError(w, http.StatusBadRequest, "invalid request body")
		return
	}
	newToken, err := h.service.Login(ctx, admin)
	if err != nil {
		switch {
		case errors.Is(err, domain.ErrInvalidCredentials):
			responseError(w, http.StatusUnauthorized, err.Error())
		default:
			responseError(w, http.StatusInternalServerError, "internal server error")
		}
		return
	}
	response := domain.AuthResponse{
		AccessToken: newToken,
		TokenType:   "Bearer",
	}

	writeJSON(w, http.StatusOK, response)
}
