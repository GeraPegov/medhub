package service

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"new_prog/internal/config"
	"new_prog/internal/domain"
	"time"

	"github.com/golang-jwt/jwt/v5"
	"golang.org/x/crypto/bcrypt"
)

type AuthRepository interface {
	Register(context.Context, string, []byte) error
	Login(context.Context, string) (int, string, error)
}

type AuthService struct {
	repository AuthRepository
}

func NewAuthService(repository AuthRepository) *AuthService {
	return &AuthService{
		repository: repository,
	}
}

func (s *AuthService) Register(ctx context.Context, admin domain.Admin) error {
	hash, err := bcrypt.GenerateFromPassword(
		[]byte(admin.Password),
		bcrypt.DefaultCost,
	)
	if err != nil {
		slog.ErrorContext(ctx, "Failed for generate password hash", "opeartion", "Register", "err", err)
		return domain.ErrGenerateHash
	}
	return s.repository.Register(ctx, admin.Login, hash)
}

func (s *AuthService) Login(ctx context.Context, admin domain.Admin) (string, error) {
	id, hash, err := s.repository.Login(ctx, admin.Login)
	if err != nil {
		return "", err
	}
	err = bcrypt.CompareHashAndPassword(
		[]byte(hash),
		[]byte(admin.Password),
	)
	if err != nil {
		return "", domain.ErrInvalidCredentials
	}
	newToken, err := GenerateToken(id)
	if err != nil {
		return "", err
	}
	return newToken, nil
}

var secretKey []byte

func GenerateKey(key *config.MedhubDB) {
	secretKey = []byte(key.SecretKey)
}

func GenerateToken(userID int) (string, error) {
	claims := domain.Claims{
		UserID: userID,
		RegisteredClaims: jwt.RegisteredClaims{
			ExpiresAt: jwt.NewNumericDate(time.Now().Add(24 * time.Hour)),
			IssuedAt:  jwt.NewNumericDate(time.Now()),
			Issuer:    "go-service",
		},
	}
	token := jwt.NewWithClaims(jwt.SigningMethodHS256, claims)
	return token.SignedString(secretKey)
}

// LimiterScope — scope сервисного токена, которым FastAPI вызывает лимитеры.
const LimiterScope = "limiter"

// GenerateServiceToken выпускает короткоживущий сервисный токен с заданным scope.
// В рабочем окружении такие токены выпускает FastAPI тем же SECRET_KEY.
func GenerateServiceToken(scope string) (string, error) {
	claims := domain.Claims{
		Scope: scope,
		RegisteredClaims: jwt.RegisteredClaims{
			ExpiresAt: jwt.NewNumericDate(time.Now().Add(time.Minute)),
			IssuedAt:  jwt.NewNumericDate(time.Now()),
			Issuer:    "medhub-app",
		},
	}
	token := jwt.NewWithClaims(jwt.SigningMethodHS256, claims)
	return token.SignedString(secretKey)
}

func ValidateToken(tokenStr string) (*domain.Claims, error) {
	token, err := jwt.ParseWithClaims(
		tokenStr,
		&domain.Claims{},
		func(token *jwt.Token) (interface{}, error) {
			if token.Method != jwt.SigningMethodHS256 {
				return nil, fmt.Errorf("unexpected signing method: %v", token.Header["alg"])
			}
			return secretKey, nil
		})
	if err != nil {
		switch {
		case errors.Is(err, jwt.ErrTokenSignatureInvalid):
			return nil, fmt.Errorf("неверная подпись JWT: %w", err)

		case errors.Is(err, jwt.ErrTokenExpired):
			return nil, fmt.Errorf("JWT истёк: %w", err)

		case errors.Is(err, jwt.ErrTokenMalformed):
			return nil, fmt.Errorf("JWT повреждён: %w", err)

		default:
			return nil, fmt.Errorf("ошибка проверки JWT: %w", err)
		}
	}
	claims, ok := token.Claims.(*domain.Claims)
	if !ok || !token.Valid {
		return nil, fmt.Errorf("invalid token")
	}

	return claims, nil
}
