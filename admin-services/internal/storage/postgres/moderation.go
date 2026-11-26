package postgres

import (
	"context"
	"encoding/json"
	"errors"
	"log/slog"
	"new_prog/internal/domain"

	"github.com/jackc/pgx/v5"
)

const moderationColumns = `
	a.id, a.user_id, u.unique_username, a.title, COALESCE(a.preview, ''), a.content,
	a.category, a.tags, COALESCE(a.difficulty, ''), a.status, COALESCE(a.cover, ''), a.created_at`

func scanModeration(row pgx.Row) (domain.ModerationArticle, error) {
	var article domain.ModerationArticle
	var tags []byte
	err := row.Scan(
		&article.Id, &article.UserID, &article.Author, &article.Title, &article.Preview,
		&article.Content, &article.Category, &tags, &article.Difficulty, &article.Status,
		&article.Cover, &article.CreatedAt,
	)
	if err != nil {
		return article, err
	}
	article.Tags = []string{}
	if len(tags) > 0 {
		if err := json.Unmarshal(tags, &article.Tags); err != nil {
			return article, err
		}
	}
	return article, nil
}

func (r *Repository) ListModeration(ctx context.Context, status string) ([]domain.ModerationArticle, error) {
	rows, err := r.pool.Query(ctx, `
		SELECT`+moderationColumns+`
		FROM articles a JOIN users u ON u.id = a.user_id
		WHERE a.status = $1
		ORDER BY a.created_at ASC`, status)
	if err != nil {
		slog.ErrorContext(ctx, "failed to list moderation queue", "operation", "ListModeration", "error", err)
		return nil, domain.ErrDatabase
	}
	defer rows.Close()

	articles := make([]domain.ModerationArticle, 0)
	for rows.Next() {
		article, err := scanModeration(rows)
		if err != nil {
			slog.ErrorContext(ctx, "failed to scan moderation article", "operation", "ListModeration", "error", err)
			return nil, domain.ErrDatabase
		}
		articles = append(articles, article)
	}
	if err := rows.Err(); err != nil {
		slog.ErrorContext(ctx, "failed while iterating moderation queue", "operation", "ListModeration", "error", err)
		return nil, domain.ErrDatabase
	}
	return articles, nil
}

func (r *Repository) GetModeration(ctx context.Context, id int) (domain.ModerationArticle, error) {
	article, err := scanModeration(r.pool.QueryRow(ctx, `
		SELECT`+moderationColumns+`
		FROM articles a JOIN users u ON u.id = a.user_id
		WHERE a.id = $1`, id))
	if err != nil {
		if errors.Is(err, pgx.ErrNoRows) {
			return article, domain.ErrRowsNotFound
		}
		slog.ErrorContext(ctx, "failed to get moderation article", "operation", "GetModeration", "article_id", id, "error", err)
		return article, domain.ErrDatabase
	}
	return article, nil
}

func (r *Repository) UpdateModeration(ctx context.Context, id int, update domain.ModerationUpdate) error {
	tags, err := json.Marshal(update.Tags)
	if err != nil {
		return domain.ErrInvalidInput
	}
	var difficulty any
	if update.Difficulty != "" {
		difficulty = update.Difficulty
	}
	result, err := r.pool.Exec(ctx, `
		UPDATE articles
		SET title = $2, preview = $3, content = $4, tags = $5::jsonb, difficulty = $6
		WHERE id = $1 AND status IN ('pending', 'rejected')`,
		id, update.Title, update.Preview, update.Content, string(tags), difficulty)
	if err != nil {
		slog.ErrorContext(ctx, "failed to update moderation article", "operation", "UpdateModeration", "article_id", id, "error", err)
		return domain.ErrDatabase
	}
	if result.RowsAffected() == 0 {
		return domain.ErrRowsNotFound
	}
	return nil
}

// Publish публикует статью, если для неё выставлена сложность.
func (r *Repository) Publish(ctx context.Context, id int) error {
	result, err := r.pool.Exec(ctx, `
		UPDATE articles SET status = 'published'
		WHERE id = $1 AND status IN ('pending', 'rejected') AND difficulty IS NOT NULL`, id)
	if err != nil {
		slog.ErrorContext(ctx, "failed to publish article", "operation", "Publish", "article_id", id, "error", err)
		return domain.ErrDatabase
	}
	if result.RowsAffected() > 0 {
		return nil
	}
	var difficulty *string
	err = r.pool.QueryRow(ctx,
		`SELECT difficulty FROM articles WHERE id = $1 AND status IN ('pending', 'rejected')`, id).Scan(&difficulty)
	if errors.Is(err, pgx.ErrNoRows) {
		return domain.ErrRowsNotFound
	}
	if err != nil {
		return domain.ErrDatabase
	}
	return domain.ErrDifficultyRequired
}

func (r *Repository) Reject(ctx context.Context, id int) error {
	result, err := r.pool.Exec(ctx,
		`UPDATE articles SET status = 'rejected' WHERE id = $1 AND status = 'pending'`, id)
	if err != nil {
		slog.ErrorContext(ctx, "failed to reject article", "operation", "Reject", "article_id", id, "error", err)
		return domain.ErrDatabase
	}
	if result.RowsAffected() == 0 {
		return domain.ErrRowsNotFound
	}
	return nil
}
