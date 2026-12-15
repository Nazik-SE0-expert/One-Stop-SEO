<?php
/**
 * Plugin Name: One-Stop SEO Helper
 * Description: Lets One-Stop SEO save SEO titles and meta descriptions (Yoast SEO, Rank Math) through the WordPress REST API after you approve a change, and shows whether the login header reaches WordPress. It adds no tracking and sends no data anywhere.
 * Version: 1.0.0
 * Requires at least: 5.6
 * Requires PHP: 7.4
 * License: GPL-2.0-or-later
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

/**
 * SEO plugin fields that One-Stop SEO may change. Yoast SEO and Rank Math do not expose these to the REST API, so
 * they are registered here. Only a logged-in user who may edit that particular page or post can change them.
 */
function onestop_seo_helper_register_meta() {
	$keys = array( '_yoast_wpseo_metadesc', '_yoast_wpseo_title', 'rank_math_description', 'rank_math_title' );
	foreach ( array( 'post', 'page' ) as $post_type ) {
		foreach ( $keys as $key ) {
			register_post_meta(
				$post_type,
				$key,
				array(
					'type'              => 'string',
					'single'            => true,
					'show_in_rest'      => true,
					'sanitize_callback' => 'sanitize_text_field',
					'auth_callback'     => function ( $allowed, $meta_key, $object_id ) {
						return current_user_can( 'edit_post', $object_id );
					},
				)
			);
		}
	}
}
add_action( 'init', 'onestop_seo_helper_register_meta' );

/**
 * Some hosts pass the Authorization header only as REDIRECT_HTTP_AUTHORIZATION. Copy it to where WordPress looks.
 * (If the server removes the header completely, the .htaccess line shown in One-Stop SEO is still needed.)
 */
if ( empty( $_SERVER['HTTP_AUTHORIZATION'] ) && ! empty( $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ) ) {
	$_SERVER['HTTP_AUTHORIZATION'] = $_SERVER['REDIRECT_HTTP_AUTHORIZATION'];
}

/**
 * GET /wp-json/onestop-seo/v1/status - the plugin version and whether THIS request's login header reached PHP.
 * It reveals nothing else about the site or its users.
 */
function onestop_seo_helper_routes() {
	register_rest_route(
		'onestop-seo/v1',
		'/status',
		array(
			'methods'             => 'GET',
			'permission_callback' => '__return_true',
			'callback'            => function () {
				return array(
					'plugin'                  => 'onestop-seo-helper',
					'version'                 => '1.0.0',
					'authorization_received'  => ! empty( $_SERVER['HTTP_AUTHORIZATION'] ) || ! empty( $_SERVER['PHP_AUTH_USER'] ),
				);
			},
		)
	);
}
add_action( 'rest_api_init', 'onestop_seo_helper_routes' );
