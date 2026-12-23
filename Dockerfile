FROM php:8.2-apache

# Install PostgreSQL client libraries needed to build PDO_PGSQL
RUN apt-get update && apt-get install -y \
    libpq-dev \
    && docker-php-ext-install pdo pdo_pgsql

# Copy your app into the container
COPY . /var/www/html/

# Optional: enable Apache mod_rewrite if needed
RUN a2enmod rewrite

# Expose port 80
EXPOSE 80